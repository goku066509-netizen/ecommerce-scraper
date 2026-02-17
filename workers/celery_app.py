"""
workers/celery_app.py

Celery configuration and setup.

Technology: Celery with Redis broker
Why Celery:
- Distributed task queue (run jobs in background)
- Async processing (don't block API)
- Reliable (auto-retry on failure)
- Scalable (add more workers)

Why Redis as broker:
- Fast (in-memory)
- Simple setup
- Already using for cache
- Supports pub/sub

Alternative brokers:
- RabbitMQ: More features, more complex
- Amazon SQS: Cloud-based, serverless
- Database: Simple but slow
"""

from celery import Celery
from celery.schedules import crontab
from config import settings
import logging

# ============================================================================
# LOGGING
# ============================================================================

logger = logging.getLogger(__name__)


# ============================================================================
# CREATE CELERY APP
# ============================================================================

# Technology: Celery application
# Why these parameters:
# - broker: Where to send tasks (Redis)
# - backend: Where to store results (Redis)
# - include: Which task modules to load

celery_app = Celery(
    "ecommerce_scraper",
    
    # Message broker URL
    # Technology: Redis as message queue
    # Why: Fast, reliable, simple
    broker=settings.CELERY_BROKER_URL,
    
    # Result backend
    # Technology: Store task results in Redis
    # Why: Check task status, get return values
    backend=settings.CELERY_RESULT_BACKEND,
    
    # Task modules to import
    # Technology: Python module path
    # Why: Celery needs to know where tasks are defined
    include=['workers.tasks']
)


# ============================================================================
# CELERY CONFIGURATION
# ============================================================================

# Technology: Celery config dict
# Why: Control task behavior, serialization, time zones

celery_app.conf.update(
    # Serialization
    # Technology: JSON serialization
    # Why: Simple, human-readable, safe
    # Alternative: pickle (not secure), msgpack (faster)
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    
    # Timezone
    # Technology: UTC timezone
    # Why: Consistent across servers, no DST issues
    timezone='UTC',
    enable_utc=True,
    
    # Task acknowledgement
    # Technology: Late acknowledgement
    # Why: If worker crashes, task is redelivered
    # How it works:
    # - False: Task removed from queue immediately (can lose tasks)
    # - True: Task removed only after completion (safer)
    task_acks_late=True,
    
    # Worker lost connection
    # Technology: Reject on worker lost
    # Why: Requeue task if worker dies mid-execution
    task_reject_on_worker_lost=True,
    
    # Task time limits
    # Technology: Soft and hard time limits
    # Why: Prevent stuck tasks from blocking worker forever
    # Soft: Warning, task can catch and cleanup
    # Hard: Kill task immediately
    task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    
    # Result expiration
    # Technology: Redis key expiration
    # Why: Don't store old results forever
    result_expires=3600,  # 1 hour
    
    # Worker settings
    # Technology: Worker process configuration
    # Why: Control concurrency and performance
    worker_prefetch_multiplier=4,  # Tasks to prefetch per worker
    worker_max_tasks_per_child=1000,  # Restart worker after N tasks (prevent memory leaks)
)


# ============================================================================
# PERIODIC TASKS (Celery Beat Schedule)
# ============================================================================

# Technology: Celery Beat scheduler
# Why: Run tasks periodically (like cron jobs)
# Alternative: System cron, APScheduler

celery_app.conf.beat_schedule = {
    
    # Scrape all categories every 6 hours
    'scrape-products-every-6-hours': {
        # Task name (from workers.tasks)
        'task': 'workers.tasks.scrape_all_categories',
        
        # Schedule
        # Technology: crontab (Unix cron syntax)
        # Why: Familiar, flexible
        # Format: crontab(minute, hour, day_of_week, day_of_month, month_of_year)
        'schedule': crontab(minute=0, hour='*/6'),  # Every 6 hours
        
        # Arguments to pass to task
        'args': (),
        
        # Keyword arguments
        'kwargs': {},
    },
    
    # Clean old price history (optional)
    'cleanup-old-data-daily': {
        'task': 'workers.tasks.cleanup_old_price_history',
        
        # Run at 3 AM every day
        # Why 3 AM: Low traffic time
        'schedule': crontab(minute=0, hour=3),
        
        # Keep last 90 days only
        'kwargs': {'days_to_keep': 90},
    },
    
    # Health check every hour (optional)
    'health-check-hourly': {
        'task': 'workers.tasks.health_check_task',
        
        # Every hour
        'schedule': crontab(minute=0, hour='*'),
    },
}


# ============================================================================
# TASK ROUTES (Advanced)
# ============================================================================

# Technology: Task routing
# Why: Send different tasks to different queues/workers
# Use case: High-priority vs low-priority tasks

celery_app.conf.task_routes = {
    # Scraping tasks go to 'scraping' queue
    'workers.tasks.scrape_product_task': {'queue': 'scraping'},
    'workers.tasks.scrape_category_task': {'queue': 'scraping'},
    'workers.tasks.scrape_all_categories': {'queue': 'scraping'},
    
    # Cleanup tasks go to 'maintenance' queue
    'workers.tasks.cleanup_old_price_history': {'queue': 'maintenance'},
    'workers.tasks.health_check_task': {'queue': 'maintenance'},
}


# ============================================================================
# SIGNAL HANDLERS (Optional)
# ============================================================================

from celery.signals import task_prerun, task_postrun, task_failure

@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **extra):
    """
    Called before task execution.
    
    Technology: Celery signals
    Why: Logging, monitoring, setup
    
    Use cases:
    - Log task start
    - Setup database connections
    - Record metrics
    """
    logger.info(f"Task {task.name} [{task_id}] starting...")


@task_postrun.connect
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, **extra):
    """
    Called after successful task execution.
    
    Technology: Celery signals
    Why: Cleanup, logging, monitoring
    
    Use cases:
    - Log task completion
    - Close connections
    - Update metrics
    """
    logger.info(f"Task {task.name} [{task_id}] completed successfully")


@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, traceback=None, **extra):
    """
    Called when task fails.
    
    Technology: Celery signals
    Why: Error logging, alerting, cleanup
    
    Use cases:
    - Log errors with stack trace
    - Send alerts (email, Slack)
    - Record failure metrics
    """
    logger.error(
        f"Task {sender.name} [{task_id}] failed: {exception}",
        exc_info=True
    )
    # Could send alert here:
    # send_slack_alert(f"Task failed: {sender.name}")


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
Starting Celery worker:

# Basic worker
celery -A workers.celery_app worker --loglevel=info

# Worker with specific queue
celery -A workers.celery_app worker --loglevel=info -Q scraping

# Multiple workers with different concurrency
celery -A workers.celery_app worker --loglevel=info --concurrency=4

# Worker with autoscaling (min 2, max 10 processes)
celery -A workers.celery_app worker --autoscale=10,2


Starting Celery Beat (scheduler):

# Basic beat
celery -A workers.celery_app beat --loglevel=info


Monitoring with Flower:

# Start Flower web UI
celery -A workers.celery_app flower --port=5555

# Access at: http://localhost:5555


Triggering tasks manually:

from workers.tasks import scrape_product_task

# Async (returns immediately)
task = scrape_product_task.delay("https://flipkart.com/product")
print(f"Task ID: {task.id}")

# Check status
print(task.status)  # PENDING, STARTED, SUCCESS, FAILURE

# Get result (blocks until complete)
result = task.get(timeout=10)
print(result)


# Trigger with countdown (delay execution)
task = scrape_product_task.apply_async(
    args=["https://flipkart.com/product"],
    countdown=60  # Execute after 60 seconds
)

# Trigger at specific time
from datetime import datetime, timedelta
eta = datetime.utcnow() + timedelta(hours=2)
task = scrape_product_task.apply_async(
    args=["https://flipkart.com/product"],
    eta=eta  # Execute at specific time
)
"""


# ============================================================================
# HEALTH CHECK
# ============================================================================

def check_celery_health():
    """
    Check if Celery is working.
    
    Technology: Celery inspect API
    Why: Health check for monitoring
    
    Returns:
        bool: True if healthy, False otherwise
    """
    try:
        # Get Celery inspector
        # Technology: Celery control inspect
        # Why: Query worker status
        inspect = celery_app.control.inspect()
        
        # Check active workers
        active_workers = inspect.active()
        
        if active_workers:
            logger.info(f"Celery healthy: {len(active_workers)} workers active")
            return True
        else:
            logger.warning("No active Celery workers found")
            return False
            
    except Exception as e:
        logger.error(f"Celery health check failed: {e}")
        return False


if __name__ == "__main__":
    """
    Test Celery configuration.
    
    Run: python -m workers.celery_app
    """
    print("Celery App Configuration:")
    print(f"Broker: {celery_app.conf.broker_url}")
    print(f"Backend: {celery_app.conf.result_backend}")
    print(f"Tasks: {celery_app.tasks.keys()}")
    print(f"Beat Schedule: {celery_app.conf.beat_schedule.keys()}")
    
    # Check health
    if check_celery_health():
        print("✅ Celery is healthy")
    else:
        print("❌ Celery is not healthy")
