"""
models/database.py

Database connection and session management.

Technology: SQLAlchemy with connection pooling
Why: 
- Connection pooling: Reuse database connections (performance)
- Session management: Handle transactions properly
- Context managers: Ensure connections are closed

Alternative: Direct psycopg2 connections
- Pro: More control, slightly less overhead
- Con: Manual connection management, no ORM benefits
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from typing import Generator
from contextlib import contextmanager
import logging

from config import settings, get_database_url
from models.schemas import Base

# ============================================================================
# LOGGING SETUP
# ============================================================================

# Technology: Python's built-in logging
# Why: Track database operations, debug connection issues
logger = logging.getLogger(__name__)


# ============================================================================
# DATABASE ENGINE CREATION
# ============================================================================

def create_db_engine():
    """
    Create SQLAlchemy engine with connection pooling.
    
    Technology: SQLAlchemy create_engine
    Why connection pooling:
    - Reuse connections instead of creating new ones (10x faster)
    - Limit concurrent connections (prevent overwhelming database)
    - Automatic connection recycling (handle stale connections)
    
    Configuration:
    - pool_size: Number of connections to keep open (default: 5)
    - max_overflow: Additional connections if pool is full (default: 10)
    - pool_recycle: Recycle connections after N seconds (prevent timeouts)
    - pool_pre_ping: Check connection health before using (catch dropped connections)
    
    Alternative: create_engine with NullPool (no pooling)
    - Use case: Short-lived scripts, not for web apps
    
    Returns:
        SQLAlchemy Engine instance
    """
    
    # Get database URL from settings
    database_url = get_database_url()
    
    # Create engine with connection pool
    # Technology: QueuePool (default)
    # Why: Thread-safe connection pool, optimal for web apps
    # Alternative pools:
    # - NullPool: No pooling (use for scripts)
    # - StaticPool: Single connection (use for SQLite)
    # - AsyncPool: For async operations
    
    engine = create_engine(
        database_url,
        
        # Connection pool settings
        poolclass=QueuePool,  # Default, but explicit is better
        pool_size=settings.DB_POOL_SIZE,  # Persistent connections
        max_overflow=settings.DB_MAX_OVERFLOW,  # Additional connections when needed
        
        # Connection recycling
        # Why: Prevent "MySQL server has gone away" errors
        # Database connections can timeout after idle period
        pool_recycle=3600,  # Recycle after 1 hour
        
        # Health check before using connection
        # Technology: pool_pre_ping
        # Why: Automatically reconnect if connection dropped
        # Cost: Extra SELECT 1 query per checkout (minimal overhead)
        pool_pre_ping=True,
        
        # Echo SQL queries (for debugging)
        # Why: See generated SQL in development
        # WARNING: Disable in production (performance + security)
        echo=settings.DB_ECHO,
        
        # Connection arguments
        # Technology: psycopg2 connection parameters
        connect_args={
            # Connection timeout
            "connect_timeout": 10,
            
            # Application name (shows up in PostgreSQL logs)
            # Why: Identify connections from this app in pg_stat_activity
            "application_name": "ecommerce_scraper",
        }
    )
    
    logger.info(f"Database engine created with pool_size={settings.DB_POOL_SIZE}")
    
    return engine


# ============================================================================
# CREATE ENGINE INSTANCE
# ============================================================================

# Create single engine instance
# Why singleton: Reuse across application, connection pool shared
# Pattern: Import this engine in other modules
engine = create_db_engine()


# ============================================================================
# SESSION FACTORY
# ============================================================================

# Create session factory
# Technology: sessionmaker
# Why: Factory pattern - create new sessions when needed
# Session = database transaction
SessionLocal = sessionmaker(
    bind=engine,
    
    # Don't auto-commit
    # Why: Explicit transaction control (commit/rollback)
    # Alternative: autocommit=True (dangerous, easy to forget commits)
    autocommit=False,
    
    # Don't auto-flush
    # Why: Control when changes are sent to database
    # Flush = send SQL to DB but don't commit
    autoflush=False,
    
    # Expire objects on commit
    # Why: Ensure fresh data after commit
    # Alternative: expire_on_commit=False (keep objects usable after commit)
    expire_on_commit=True
)


# ============================================================================
# DATABASE SESSION DEPENDENCY
# ============================================================================

def get_db() -> Generator[Session, None, None]:
    """
    Dependency for FastAPI routes.
    
    Technology: Python generator with yield
    Why: Clean resource management with automatic cleanup
    
    Usage in FastAPI:
        @app.get("/products")
        def get_products(db: Session = Depends(get_db)):
            products = db.query(Product).all()
            return products
    
    How it works:
    1. Creates new session
    2. Yields session to route handler
    3. Automatically closes session after request (even if error)
    
    Alternative: Manual session management
    - More control but error-prone (forget to close = connection leak)
    
    Yields:
        Database session
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        # Always close session (even if exception)
        # Why: Prevent connection leaks
        db.close()


# ============================================================================
# CONTEXT MANAGER FOR SCRIPTS
# ============================================================================

@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """
    Context manager for database sessions in scripts.
    
    Technology: @contextmanager decorator
    Why: Use with 'with' statement for automatic cleanup
    
    Usage in scripts:
        with get_db_session() as db:
            products = db.query(Product).all()
            # Session automatically closed after block
    
    Alternative: Manual session creation
        db = SessionLocal()
        try:
            products = db.query(Product).all()
        finally:
            db.close()
    
    Yields:
        Database session
    """
    db = SessionLocal()
    try:
        yield db
        # Commit if no exception
        db.commit()
    except Exception as e:
        # Rollback on error
        # Why: Maintain database consistency
        db.rollback()
        logger.error(f"Database error: {e}", exc_info=True)
        raise
    finally:
        # Always close session
        db.close()


# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

def init_db():
    """
    Initialize database (create all tables).
    
    Technology: SQLAlchemy metadata.create_all()
    Why: Creates tables if they don't exist (idempotent)
    
    Usage:
    - Run once when setting up new database
    - Safe to run multiple times (won't drop existing data)
    
    Alternative: Alembic migrations
    - Pro: Version control for schema changes
    - Con: More complex setup
    - Recommendation: Use Alembic for production
    
    Note: In production, use Alembic migrations instead
    This is primarily for development and testing
    """
    logger.info("Creating database tables...")
    
    # Import models to register them
    # Why: SQLAlchemy needs to know about models before creating tables
    from models.schemas import Category, Product, PriceHistory
    
    # Create all tables
    # Technology: metadata.create_all()
    # Why: Reads model definitions and creates corresponding tables
    # Safe: Only creates tables that don't exist (IF NOT EXISTS)
    Base.metadata.create_all(bind=engine)
    
    logger.info("Database tables created successfully")


def drop_db():
    """
    Drop all database tables (DANGEROUS - use only in development).
    
    Technology: SQLAlchemy metadata.drop_all()
    Why: Clean slate for testing
    
    WARNING: This deletes ALL data
    - Only use in development/testing
    - Never use in production
    
    Alternative: Alembic downgrade
    - Safer, reversible migrations
    """
    logger.warning("Dropping all database tables...")
    Base.metadata.drop_all(bind=engine)
    logger.info("All tables dropped")


# ============================================================================
# DATABASE HEALTH CHECK
# ============================================================================

def check_db_connection() -> bool:
    """
    Check if database connection is working.
    
    Technology: SQLAlchemy engine.connect()
    Why: Health check for monitoring, deployment validation
    
    Usage:
    - API health endpoint
    - Pre-flight check before starting app
    - Monitoring alerts
    
    Returns:
        True if connection successful, False otherwise
    """
    try:
        # Try to connect and execute simple query
        # Technology: SELECT 1 (database-agnostic)
        with engine.connect() as connection:
            connection.execute("SELECT 1")
        
        logger.info("Database connection successful")
        return True
        
    except Exception as e:
        logger.error(f"Database connection failed: {e}", exc_info=True)
        return False


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
Example usage in different contexts:

# 1. FastAPI route (automatic session management)
@app.get("/products")
def get_products(db: Session = Depends(get_db)):
    products = db.query(Product).all()
    return products

# 2. Script with context manager
with get_db_session() as db:
    product = Product(name="Test", url="http://test.com")
    db.add(product)
    # Automatically commits on success

# 3. Manual session management (not recommended)
db = SessionLocal()
try:
    products = db.query(Product).all()
    db.commit()
except:
    db.rollback()
    raise
finally:
    db.close()

# 4. Initialize database
if __name__ == "__main__":
    init_db()
"""
