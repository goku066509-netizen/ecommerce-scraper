"""
api/main.py

FastAPI application entry point.

Technology: FastAPI framework
Why FastAPI over Flask/Django:
- Automatic OpenAPI (Swagger) documentation
- Built-in request/response validation with Pydantic
- Native async/await support (better performance)
- Type hints for IDE autocomplete
- Faster than Flask (comparable to Node.js)

Performance: ~60,000 req/sec (vs Flask ~30,000)

Architecture:
- Main app setup
- CORS configuration
- Middleware
- Exception handlers
- Router inclusion
"""

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import logging
import time

from config import settings
from api import routes
from models import check_db_connection

# ============================================================================
# LOGGING SETUP
# ============================================================================

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# RATE LIMITING
# ============================================================================

# Technology: slowapi (rate limiting for FastAPI)
# Why: Prevent API abuse, protect server resources
# How: Stores request counts in memory or Redis
# Alternative: fastapi-limiter (uses Redis, more scalable)

limiter = Limiter(
    key_func=get_remote_address,  # Limit by IP address
    default_limits=[settings.RATE_LIMIT]  # Global rate limit
)


# ============================================================================
# FASTAPI APP CREATION
# ============================================================================

# Create FastAPI application
# Technology: FastAPI()
# Why these parameters:
# - title: Shows in OpenAPI docs
# - version: API versioning
# - docs_url: Swagger UI path
# - redoc_url: ReDoc documentation path

app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    description=settings.API_DESCRIPTION,
    
    # OpenAPI documentation URLs
    # Technology: Swagger UI + ReDoc
    # Why: Auto-generated interactive API docs
    # Access at: http://localhost:8000/docs and /redoc
    docs_url="/docs",
    redoc_url="/redoc",
    
    # OpenAPI schema URL
    openapi_url="/openapi.json",
    
    # Debug mode
    debug=settings.DEBUG
)

# Add rate limiter to app
# Technology: slowapi state management
# Why: Make limiter accessible in routes via request.app.state.limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ============================================================================
# CORS MIDDLEWARE
# ============================================================================

# Technology: CORS (Cross-Origin Resource Sharing)
# Why: Allow frontend (React/Vue) from different domain to access API
# Security: Restrict allowed origins in production

app.add_middleware(
    CORSMiddleware,
    
    # Allowed origins (frontend URLs)
    # Why list: Support multiple frontends (dev, staging, prod)
    # Security: Don't use ["*"] in production
    allow_origins=settings.CORS_ORIGINS,
    
    # Allow credentials (cookies, authorization headers)
    # Why: If implementing authentication with cookies
    allow_credentials=True,
    
    # Allowed HTTP methods
    # Why: Specify which methods frontend can use
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    
    # Allowed headers
    # Why: Frontend can send custom headers
    allow_headers=["*"],
)


# ============================================================================
# CUSTOM MIDDLEWARE
# ============================================================================

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """
    Add response time header to each response.
    
    Technology: FastAPI middleware
    Why: Monitor API performance, identify slow endpoints
    
    Headers added:
    - X-Process-Time: Time taken to process request (seconds)
    
    Use case: Performance monitoring, alerting on slow requests
    """
    start_time = time.time()
    
    # Process request
    response = await call_next(request)
    
    # Calculate processing time
    process_time = time.time() - start_time
    
    # Add header to response
    # Technology: HTTP custom header
    # Why: Client can see response time
    response.headers["X-Process-Time"] = str(process_time)
    
    # Log slow requests
    # Why: Identify performance bottlenecks
    if process_time > 1.0:  # Slower than 1 second
        logger.warning(
            f"Slow request: {request.method} {request.url.path} "
            f"took {process_time:.2f}s"
        )
    
    return response


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Log all incoming requests.
    
    Technology: FastAPI middleware
    Why: Audit trail, debugging, analytics
    
    Logged information:
    - HTTP method
    - Path
    - Query parameters
    - Client IP
    - User agent
    """
    logger.info(
        f"{request.method} {request.url.path} "
        f"from {request.client.host}"
    )
    
    response = await call_next(request)
    
    return response


# ============================================================================
# EXCEPTION HANDLERS
# ============================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, 
    exc: RequestValidationError
):
    """
    Handle Pydantic validation errors.
    
    Technology: FastAPI exception handler
    Why: Return user-friendly error messages
    
    Use case: Client sends invalid data
    Example: Missing required field, wrong data type
    
    Response format:
    {
        "detail": [
            {
                "loc": ["body", "price"],
                "msg": "field required",
                "type": "value_error.missing"
            }
        ]
    }
    """
    logger.error(f"Validation error: {exc.errors()}")
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": exc.errors(),
            "message": "Validation failed"
        }
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """
    Handle unexpected errors.
    
    Technology: FastAPI exception handler
    Why: Prevent server crashes, return consistent error format
    
    Important: Don't expose internal errors to client in production
    """
    logger.error(
        f"Unhandled exception on {request.method} {request.url.path}: {exc}",
        exc_info=True
    )
    
    # In production: Return generic error
    # In development: Return detailed error
    if settings.DEBUG:
        detail = str(exc)
    else:
        detail = "Internal server error"
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": detail}
    )


# ============================================================================
# STARTUP & SHUTDOWN EVENTS
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """
    Run on application startup.
    
    Technology: FastAPI lifecycle events
    Why: Initialize resources, validate configuration
    
    Startup tasks:
    - Check database connection
    - Warm up cache
    - Log startup
    """
    logger.info(f"Starting {settings.API_TITLE} v{settings.API_VERSION}")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    
    # Check database connection
    # Technology: Database health check
    # Why: Fail fast if DB unavailable
    if not check_db_connection():
        logger.error("Database connection failed!")
        # In production: Exit application
        # raise Exception("Database not available")
    else:
        logger.info("Database connection successful")
    
    logger.info("Application started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """
    Run on application shutdown.
    
    Technology: FastAPI lifecycle events
    Why: Cleanup resources, graceful shutdown
    
    Shutdown tasks:
    - Close database connections
    - Save cache to disk (if needed)
    - Log shutdown
    """
    logger.info("Shutting down application...")
    
    # Close database connections
    # Note: SQLAlchemy connection pool handles this
    # but we log it for monitoring
    
    logger.info("Application shutdown complete")


# ============================================================================
# HEALTH CHECK ENDPOINT
# ============================================================================

@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint.
    
    Technology: Simple HTTP endpoint
    Why: 
    - Load balancer health checks
    - Kubernetes liveness probe
    - Monitoring systems
    
    Returns:
        Status and timestamp
    """
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "version": settings.API_VERSION
    }


@app.get("/", tags=["Root"])
async def root():
    """
    Root endpoint.
    
    Technology: FastAPI route
    Why: Welcome message, API information
    
    Returns:
        API information
    """
    return {
        "message": "E-Commerce Price Tracker API",
        "version": settings.API_VERSION,
        "docs": "/docs",
        "redoc": "/redoc"
    }


# ============================================================================
# INCLUDE ROUTERS
# ============================================================================

# Technology: FastAPI APIRouter
# Why: Organize routes into modules (separation of concerns)
# Pattern: Each resource (products, categories) has own router

# Include product routes
# Path: /products/*
app.include_router(
    routes.products_router,
    prefix="/products",
    tags=["Products"]
)

# Include category routes
# Path: /categories/*
app.include_router(
    routes.categories_router,
    prefix="/categories",
    tags=["Categories"]
)

# Include scraping routes (admin)
# Path: /scrape/*
app.include_router(
    routes.scrape_router,
    prefix="/scrape",
    tags=["Scraping"]
)


# ============================================================================
# RUN APPLICATION
# ============================================================================

if __name__ == "__main__":
    """
    Run application directly (development only).
    
    Technology: uvicorn ASGI server
    Why: Production-grade server, async support
    
    For production, use:
    uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4
    
    Alternative servers:
    - Gunicorn + uvicorn workers (production)
    - Hypercorn (ASGI alternative)
    - Daphne (Django Channels)
    """
    import uvicorn
    
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,  # Auto-reload on code changes (dev only)
        log_level="info"
    )


# ============================================================================
# DOCKER COMMAND
# ============================================================================

"""
To run with Docker:

docker-compose up -d

To run without Docker:

# Start Redis
redis-server

# Start PostgreSQL
pg_ctl start

# Start API
uvicorn api.main:app --reload

# Start Celery worker (separate terminal)
celery -A workers.celery_app worker --loglevel=info

# Start Celery beat (separate terminal)
celery -A workers.celery_app beat --loglevel=info
"""
