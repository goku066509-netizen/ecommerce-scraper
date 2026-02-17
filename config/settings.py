"""
config/settings.py

Configuration management for the entire application.

Technology: pydantic-settings
Why: Type-safe configuration with validation, auto-loads from .env file
Alternative: python-decouple (simpler but less features), configparser (manual parsing)

This centralizes all configuration to avoid hardcoded values scattered in code.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
import os


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    Technology: Pydantic BaseSettings
    Why: 
    - Automatically loads from .env file
    - Type validation (ensures DATABASE_URL is a string, etc.)
    - Default values prevent crashes if env var missing
    - IDE autocomplete support
    
    Alternative approach: os.getenv() - simpler but no validation
    """
    
    # ============================================================================
    # APPLICATION SETTINGS
    # ============================================================================
    
    # API Configuration
    # These control the FastAPI application metadata
    API_TITLE: str = "E-Commerce Price Tracker API"
    API_VERSION: str = "1.0.0"
    API_DESCRIPTION: str = "REST API for tracking product prices across e-commerce sites"
    
    # Environment (development, staging, production)
    # Why separate environments: Different configs for dev/prod
    ENVIRONMENT: str = "development"
    
    # Debug mode
    # Why: Enable detailed error messages in development, disable in production
    DEBUG: bool = True
    
    # ============================================================================
    # DATABASE SETTINGS
    # ============================================================================
    
    # PostgreSQL connection URL
    # Format: postgresql://username:password@host:port/database
    # Why PostgreSQL: ACID compliance, excellent for time-series price data
    # Alternative: SQLite for development (sqlite:///./ecommerce.db)
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/ecommerce"
    
    # Database pool size
    # Why: Reuse connections instead of creating new ones (performance)
    # Technology: SQLAlchemy connection pooling
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    
    # Echo SQL queries (for debugging)
    # Why: See generated SQL in logs during development
    DB_ECHO: bool = False
    
    # ============================================================================
    # REDIS SETTINGS
    # ============================================================================
    
    # Redis connection URL
    # Why Redis: In-memory cache (sub-millisecond latency) + message broker
    # Alternative: Memcached (caching only), RabbitMQ (message broker only)
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Cache TTL (Time To Live) in seconds
    # Why different TTLs: Balance freshness vs performance
    CACHE_TTL_PRODUCTS_LIST: int = 900  # 15 minutes - list changes frequently
    CACHE_TTL_PRODUCT_DETAIL: int = 1800  # 30 minutes - individual products more stable
    CACHE_TTL_CATEGORIES: int = 3600  # 1 hour - categories rarely change
    
    # ============================================================================
    # CELERY SETTINGS (Background Jobs)
    # ============================================================================
    
    # Celery broker (message queue)
    # Why Celery: Distributed task queue for long-running scraping jobs
    # Why Redis as broker: Fast, reliable, already using for cache
    # Alternative brokers: RabbitMQ (more features), Amazon SQS (cloud)
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    
    # Task execution settings
    # Why task_acks_late: Ensure task redelivery if worker crashes
    CELERY_TASK_ACKS_LATE: bool = True
    
    # Worker concurrency (number of worker processes)
    # Why: Parallel scraping of multiple products
    # Recommendation: 2-4 per CPU core
    CELERY_WORKER_CONCURRENCY: int = 4
    
    # Task time limits
    # Why: Prevent stuck tasks from blocking worker indefinitely
    CELERY_TASK_TIME_LIMIT: int = 600  # 10 minutes max per task
    CELERY_TASK_SOFT_TIME_LIMIT: int = 540  # 9 minutes warning
    
    # ============================================================================
    # WEB SCRAPING SETTINGS
    # ============================================================================
    
    # Scraping intervals
    # Why periodic scraping: Track price changes over time
    # Technology: Celery Beat (scheduler)
    SCRAPE_INTERVAL_HOURS: int = 6  # Run every 6 hours
    
    # Request delays (to appear human)
    # Why random delays: Avoid pattern detection by anti-bot systems
    # Range: 2-5 seconds between requests
    REQUEST_DELAY_MIN: int = 2
    REQUEST_DELAY_MAX: int = 5
    
    # User-Agent rotation
    # Why: Appear as different browsers to avoid blocks
    USER_AGENTS: list = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    ]
    
    # Selenium settings
    # Why headless: Faster, uses less memory (no GUI)
    SELENIUM_HEADLESS: bool = True
    
    # Browser timeout (seconds)
    # Why: Prevent hanging on slow-loading pages
    SELENIUM_PAGE_TIMEOUT: int = 30
    
    # Retry configuration
    # Technology: tenacity library for retry logic
    # Why exponential backoff: Don't overwhelm server, gradually increase wait time
    MAX_RETRIES: int = 3
    RETRY_MULTIPLIER: int = 2  # Wait 2s, then 4s, then 8s
    
    # ============================================================================
    # API SETTINGS
    # ============================================================================
    
    # CORS (Cross-Origin Resource Sharing)
    # Why: Allow frontend from different domain to access API
    # Security: Restrict in production to specific domains
    CORS_ORIGINS: list = [
        "http://localhost:3000",  # React frontend
        "http://localhost:8080",  # Vue frontend
    ]
    
    # Rate limiting
    # Technology: slowapi library
    # Why: Prevent API abuse, protect server resources
    RATE_LIMIT: str = "100/minute"  # Max 100 requests per minute per IP
    
    # Pagination defaults
    # Why pagination: Don't send thousands of products in one response
    DEFAULT_PAGE_SIZE: int = 10
    MAX_PAGE_SIZE: int = 100  # Prevent excessive data transfer
    
    # ============================================================================
    # LOGGING SETTINGS
    # ============================================================================
    
    # Log level
    # Why different levels: INFO for prod (less verbose), DEBUG for development
    # Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_LEVEL: str = "INFO"
    
    # Log file path
    # Why file logging: Persist logs for debugging, analysis
    LOG_FILE: str = "logs/app.log"
    
    # Log rotation
    # Why: Prevent log files from growing too large
    # Technology: Python's RotatingFileHandler
    LOG_MAX_BYTES: int = 10485760  # 10MB
    LOG_BACKUP_COUNT: int = 5  # Keep 5 old log files
    
    # ============================================================================
    # SECURITY SETTINGS
    # ============================================================================
    
    # Secret key for JWT tokens (if implementing authentication later)
    # Why: Sign tokens to prevent tampering
    # Generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"
    SECRET_KEY: str = "your-secret-key-change-in-production"
    
    # Algorithm for JWT
    # Why HS256: Symmetric, fast, sufficient for most use cases
    # Alternative: RS256 (asymmetric, more complex)
    ALGORITHM: str = "HS256"
    
    # Token expiration
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # ============================================================================
    # PROXY SETTINGS (Optional)
    # ============================================================================
    
    # Proxy rotation for avoiding IP blocks
    # Why: Distribute requests across multiple IPs
    # Format: ["http://proxy1:port", "http://proxy2:port"]
    PROXY_LIST: Optional[list] = None
    
    # Proxy rotation strategy
    # Options: "random", "round_robin"
    PROXY_STRATEGY: str = "random"
    
    # ============================================================================
    # MODEL CONFIGURATION
    # ============================================================================
    
    # Pydantic settings configuration
    # Technology: pydantic-settings
    # Why env_file: Auto-load from .env file
    # Why case_sensitive: Environment vars are case-sensitive on Linux
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow"  # Allow extra fields (flexibility)
    )


# ============================================================================
# CREATE SINGLETON INSTANCE
# ============================================================================

# Create single instance of settings
# Why singleton: Load environment variables once, reuse everywhere
# Pattern: Import this instance in other modules
settings = Settings()


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_database_url() -> str:
    """
    Get database URL with proper formatting.
    
    Technology: String manipulation
    Why: Handle different URL formats (sync vs async)
    
    Returns:
        Properly formatted database URL
    """
    url = settings.DATABASE_URL
    
    # Convert postgres:// to postgresql:// (new SQLAlchemy format)
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    
    return url


def get_async_database_url() -> str:
    """
    Get async database URL for asyncpg driver.
    
    Technology: asyncpg (async PostgreSQL driver)
    Why: Better performance for async FastAPI
    
    Returns:
        Async database URL
    """
    url = get_database_url()
    
    # Replace postgresql:// with postgresql+asyncpg://
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    
    return url


def ensure_directories():
    """
    Create necessary directories if they don't exist.
    
    Technology: os.makedirs
    Why: Prevent errors when writing logs or exports
    
    Directories created:
    - logs/ - Application logs
    - exports/ - Data exports (CSV, JSON)
    - downloads/ - Temporary file storage
    """
    directories = [
        "logs",
        "exports",
        "downloads",
        "screenshots"  # Selenium screenshots for debugging
    ]
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)


# Create directories on import
# Why: Ensure directories exist before app starts
ensure_directories()


# ============================================================================
# EXAMPLE USAGE IN OTHER MODULES
# ============================================================================

"""
# In other files, import settings like this:

from config.settings import settings

# Access configuration
database_url = settings.DATABASE_URL
cache_ttl = settings.CACHE_TTL_PRODUCTS_LIST

# Use in SQLAlchemy
engine = create_engine(settings.DATABASE_URL, pool_size=settings.DB_POOL_SIZE)

# Use in Redis
redis_client = redis.from_url(settings.REDIS_URL)

# Use in API
@app.get("/products")
async def get_products(limit: int = settings.DEFAULT_PAGE_SIZE):
    pass
"""
