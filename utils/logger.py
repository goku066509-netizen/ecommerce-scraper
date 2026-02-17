"""
utils/logger.py

Centralized logging configuration.

Technology: Python's built-in logging module
Why:
- Better than print() (has levels, formatting, routing)
- Structured logging (consistent format)
- Multiple handlers (console + file)
- Log rotation (prevent huge files)
- Different levels for different environments

Alternative logging solutions:
- loguru: Simpler API, colorful output
- structlog: Structured JSON logging
- Python-JSON-logger: JSON format for log aggregators
"""

import logging
import logging.handlers
import sys
import os
from datetime import datetime
from config import settings


# ============================================================================
# LOG LEVELS EXPLAINED
# ============================================================================

"""
Python logging has 5 levels (from least to most severe):

1. DEBUG (10): Detailed info for debugging
   Use: Development only, trace code execution
   Example: "Entering function X with params Y"

2. INFO (20): General informational messages
   Use: Confirming things work as expected
   Example: "Scraper started", "Product saved"

3. WARNING (30): Something unexpected but handled
   Use: Degraded functionality, use deprecated API
   Example: "Selector not found, using fallback"

4. ERROR (40): Something failed but app continues
   Use: Caught exceptions, failed operations
   Example: "Failed to scrape product", "Database query failed"

5. CRITICAL (50): Severe error, app might crash
   Use: Unrecoverable errors
   Example: "Database unavailable", "Out of memory"
"""


# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

def setup_logger(
    name: str,
    level: str = None,
    log_file: str = None,
    console: bool = True
) -> logging.Logger:
    """
    Set up logger with console and file handlers.
    
    Technology: Python logging with handlers
    Why: Centralized logging configuration
    
    Args:
        name: Logger name (usually __name__)
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file (None = use settings)
        console: Whether to log to console
        
    Returns:
        Configured logger instance
        
    Usage:
        logger = setup_logger(__name__)
        logger.info("Something happened")
        logger.error("Something failed", exc_info=True)
    """
    
    # Create logger
    # Technology: logging.getLogger()
    # Why: Get or create logger by name
    logger = logging.getLogger(name)
    
    # Set log level
    # Technology: Log level from settings
    # Why: Different verbosity for dev/prod
    log_level = level or settings.LOG_LEVEL
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Clear existing handlers
    # Why: Prevent duplicate logs if setup called multiple times
    logger.handlers.clear()
    
    # ========================================================================
    # CONSOLE HANDLER (prints to terminal)
    # ========================================================================
    
    if console:
        # Create console handler
        # Technology: StreamHandler (writes to stdout)
        # Why: See logs in terminal during development
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        
        # Format for console
        # Technology: Logging formatter
        # Why: Human-readable format with colors (optional)
        console_format = logging.Formatter(
            # Format: [TIME] LEVEL - MODULE - MESSAGE
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_format)
        
        logger.addHandler(console_handler)
    
    # ========================================================================
    # FILE HANDLER (writes to log file)
    # ========================================================================
    
    # Ensure logs directory exists
    log_file_path = log_file or settings.LOG_FILE
    log_dir = os.path.dirname(log_file_path)
    
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
    
    # Create rotating file handler
    # Technology: RotatingFileHandler
    # Why: Prevent log file from growing infinitely
    # How: When file reaches maxBytes, rename it and start new file
    # Keeps backupCount old files
    file_handler = logging.handlers.RotatingFileHandler(
        log_file_path,
        maxBytes=settings.LOG_MAX_BYTES,  # 10MB default
        backupCount=settings.LOG_BACKUP_COUNT,  # Keep 5 old files
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)  # Log everything to file
    
    # Format for file (more detailed than console)
    # Technology: Extended log format
    # Why: Include more info for debugging (file, line number, thread)
    file_format = logging.Formatter(
        fmt='%(asctime)s - %(name)s - [%(levelname)s] - '
            '%(filename)s:%(lineno)d - %(funcName)s() - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    
    logger.addHandler(file_handler)
    
    return logger


# ============================================================================
# STRUCTURED LOGGING (Advanced)
# ============================================================================

class StructuredLogger:
    """
    Structured logging with context.
    
    Technology: Custom logger wrapper
    Why: Add consistent context to all log messages
    
    Use case: Include request ID, user ID in every log
    
    Example:
        logger = StructuredLogger(__name__, context={"request_id": "abc123"})
        logger.info("Processing request")
        # Logs: "Processing request | request_id=abc123"
    """
    
    def __init__(self, name: str, context: dict = None):
        self.logger = setup_logger(name)
        self.context = context or {}
    
    def _format_message(self, message: str) -> str:
        """Add context to message."""
        if not self.context:
            return message
        
        context_str = " | ".join(f"{k}={v}" for k, v in self.context.items())
        return f"{message} | {context_str}"
    
    def debug(self, message: str, **kwargs):
        self.logger.debug(self._format_message(message), **kwargs)
    
    def info(self, message: str, **kwargs):
        self.logger.info(self._format_message(message), **kwargs)
    
    def warning(self, message: str, **kwargs):
        self.logger.warning(self._format_message(message), **kwargs)
    
    def error(self, message: str, **kwargs):
        self.logger.error(self._format_message(message), **kwargs)
    
    def critical(self, message: str, **kwargs):
        self.logger.critical(self._format_message(message), **kwargs)


# ============================================================================
# TIMING CONTEXT MANAGER
# ============================================================================

class LogExecutionTime:
    """
    Context manager to log function execution time.
    
    Technology: Python context manager + logging
    Why: Measure performance, identify slow operations
    
    Usage:
        with LogExecutionTime("scraping product"):
            scraper.scrape_product(url)
        # Logs: "scraping product took 2.34 seconds"
    """
    
    def __init__(self, operation_name: str, logger: logging.Logger = None):
        self.operation_name = operation_name
        self.logger = logger or logging.getLogger(__name__)
        self.start_time = None
    
    def __enter__(self):
        import time
        self.start_time = time.time()
        self.logger.info(f"Starting: {self.operation_name}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        import time
        duration = time.time() - self.start_time
        
        if exc_type is None:
            # Success
            self.logger.info(
                f"Completed: {self.operation_name} "
                f"(took {duration:.2f}s)"
            )
        else:
            # Failed
            self.logger.error(
                f"Failed: {self.operation_name} "
                f"(took {duration:.2f}s) - {exc_val}"
            )
        
        # Don't suppress exception
        return False


# ============================================================================
# LOG AGGREGATION (Production)
# ============================================================================

def setup_json_logging(name: str) -> logging.Logger:
    """
    Set up JSON-formatted logging for log aggregators.
    
    Technology: JSON structured logs
    Why: Parse logs with ELK, Splunk, CloudWatch
    
    Format:
        {
            "timestamp": "2024-01-15T10:30:00Z",
            "level": "INFO",
            "logger": "scrapers.flipkart",
            "message": "Product scraped",
            "extra": {"product_id": 123}
        }
    
    Use case: Production environments with log aggregation
    
    Note: Requires python-json-logger package
    """
    try:
        from pythonjsonlogger import jsonlogger
        
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        
        # JSON formatter
        json_handler = logging.StreamHandler()
        formatter = jsonlogger.JsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s',
            rename_fields={"levelname": "level", "asctime": "timestamp"}
        )
        json_handler.setFormatter(formatter)
        
        logger.addHandler(json_handler)
        return logger
        
    except ImportError:
        # Fallback to regular logging
        return setup_logger(name)


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
# 1. Basic usage
from utils.logger import setup_logger

logger = setup_logger(__name__)

logger.debug("Detailed debugging info")
logger.info("Something happened")
logger.warning("Something unexpected")
logger.error("Something failed")
logger.critical("System is broken!")


# 2. Logging exceptions
try:
    risky_operation()
except Exception as e:
    # exc_info=True includes stack trace
    logger.error("Operation failed", exc_info=True)


# 3. Structured logging
from utils.logger import StructuredLogger

logger = StructuredLogger(__name__, context={
    "request_id": "abc123",
    "user_id": 456
})

logger.info("Processing request")
# Logs: "Processing request | request_id=abc123 | user_id=456"


# 4. Timing operations
from utils.logger import LogExecutionTime

logger = setup_logger(__name__)

with LogExecutionTime("database query", logger):
    result = db.query(Product).all()
# Logs: "Starting: database query"
# Logs: "Completed: database query (took 0.15s)"


# 5. Different log levels for different modules
import logging

# Root logger (all modules)
logging.basicConfig(level=logging.INFO)

# Specific module (more verbose)
logging.getLogger("scrapers").setLevel(logging.DEBUG)

# Quiet noisy library
logging.getLogger("urllib3").setLevel(logging.WARNING)


# 6. In production (JSON format)
from utils.logger import setup_json_logging

logger = setup_json_logging(__name__)
logger.info("Production log", extra={"environment": "prod"})
"""


# ============================================================================
# LOG ANALYSIS HELPERS
# ============================================================================

def analyze_log_file(log_file: str = None) -> dict:
    """
    Analyze log file for errors and warnings.
    
    Technology: Log parsing
    Why: Quick overview of issues
    
    Returns:
        dict: Log statistics
    """
    log_file = log_file or settings.LOG_FILE
    
    if not os.path.exists(log_file):
        return {"error": "Log file not found"}
    
    stats = {
        "total_lines": 0,
        "errors": 0,
        "warnings": 0,
        "recent_errors": []
    }
    
    try:
        with open(log_file, 'r') as f:
            for line in f:
                stats["total_lines"] += 1
                
                if "ERROR" in line:
                    stats["errors"] += 1
                    if len(stats["recent_errors"]) < 10:
                        stats["recent_errors"].append(line.strip())
                
                if "WARNING" in line:
                    stats["warnings"] += 1
        
        return stats
        
    except Exception as e:
        return {"error": str(e)}


# ============================================================================
# INITIALIZATION
# ============================================================================

# Create default logger for this module
logger = setup_logger(__name__)
logger.info("Logging system initialized")
