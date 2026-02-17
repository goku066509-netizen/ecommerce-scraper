"""
workers/tasks.py

Background task definitions.

Technology: Celery tasks
Why:
- Long-running scraping shouldn't block API
- Retry on failure automatically
- Schedule periodic scraping
- Distribute work across multiple workers

Pattern: Each task is a function decorated with @celery_app.task
"""

from workers.celery_app import celery_app
from scrapers import FlipkartScraper
from models import get_db_session, Product, Category, PriceHistory
from datetime import datetime, timedelta
import logging

# ============================================================================
# LOGGING
# ============================================================================

logger = logging.getLogger(__name__)


# ============================================================================
# SCRAPING TASKS
# ============================================================================

@celery_app.task(bind=True, max_retries=3)
def scrape_product_task(self, url: str, category_id: int = None):
    """
    Scrape single product in background.
    
    Technology: Celery task with retry
    Why bind=True: Access task instance (for retry)
    Why max_retries=3: Try up to 3 times on failure
    
    Args:
        self: Task instance (auto-injected when bind=True)
        url: Product URL to scrape
        category_id: Category to assign product to
        
    Returns:
        dict: {"status": "success", "product_id": 123}
        
    Raises:
        Retry: If scraping fails, retry after delay
    """
    try:
        logger.info(f"Starting scrape task for: {url}")
        
        # 1. Create scraper
        # Technology: Context manager (with statement)
        # Why: Automatic cleanup (closes browser)
        with FlipkartScraper(headless=True) as scraper:
            # 2. Scrape product
            # Technology: Selenium + BeautifulSoup
            # Why: Handle JavaScript-rendered pages
            product_data = scraper.scrape_product(url)
        
        # Check if scraping succeeded
        if not product_data:
            logger.error(f"Scraping returned no data for: {url}")
            raise Exception("No data scraped")
        
        # 3. Save to database
        # Technology: SQLAlchemy ORM + context manager
        # Why: Safe transaction handling
        with get_db_session() as db:
            
            # Check if product already exists (by URL)
            # Technology: SQLAlchemy query filter
            # Why: Avoid duplicates
            existing_product = db.query(Product).filter(
                Product.url == url
            ).first()
            
            if existing_product:
                # Update existing product
                logger.info(f"Updating existing product: {existing_product.id}")
                
                # Store old price for comparison
                old_price = existing_product.current_price
                
                # Update fields
                existing_product.name = product_data['name']
                existing_product.current_price = product_data['current_price']
                existing_product.original_price = product_data.get('original_price')
                existing_product.rating = product_data.get('rating')
                existing_product.review_count = product_data.get('review_count')
                existing_product.image_url = product_data.get('image_url')
                existing_product.availability = product_data.get('availability', True)
                existing_product.last_scraped = datetime.utcnow()
                
                db.commit()
                product_id = existing_product.id
                
                # Add to price history if price changed
                # Technology: Price tracking
                # Why: Track price changes over time
                if old_price != product_data['current_price']:
                    logger.info(f"Price changed: {old_price} → {product_data['current_price']}")
                    price_history = PriceHistory(
                        product_id=product_id,
                        price=product_data['current_price']
                    )
                    db.add(price_history)
                    db.commit()
                
            else:
                # Create new product
                logger.info("Creating new product")
                product = Product(
                    name=product_data['name'],
                    category_id=category_id,
                    url=url,
                    image_url=product_data.get('image_url'),
                    current_price=product_data['current_price'],
                    original_price=product_data.get('original_price'),
                    rating=product_data.get('rating'),
                    review_count=product_data.get('review_count'),
                    availability=product_data.get('availability', True),
                    last_scraped=datetime.utcnow()
                )
                db.add(product)
                db.commit()
                product_id = product.id
                
                # Add initial price history
                price_history = PriceHistory(
                    product_id=product_id,
                    price=product_data['current_price']
                )
                db.add(price_history)
                db.commit()
        
        logger.info(f"Task completed successfully for product {product_id}")
        
        return {
            "status": "success",
            "product_id": product_id,
            "name": product_data['name'],
            "price": float(product_data['current_price'])
        }
        
    except Exception as e:
        logger.error(f"Task failed: {e}", exc_info=True)
        
        # Retry logic
        # Technology: Exponential backoff
        # Why: Don't hammer server if it's down
        # Countdown: 60s, 120s, 240s (doubles each time)
        try:
            raise self.retry(
                exc=e,
                countdown=60 * (2 ** self.request.retries)  # Exponential backoff
            )
        except self.MaxRetriesExceededError:
            logger.error(f"Max retries exceeded for {url}")
            return {
                "status": "failed",
                "error": str(e),
                "url": url
            }


@celery_app.task(bind=True, max_retries=2)
def scrape_category_task(self, category_url: str, category_id: int, max_products: int = 20):
    """
    Scrape entire category/listing page.
    
    Technology: Celery task that spawns sub-tasks
    Why: Break large job into smaller tasks
    
    Args:
        category_url: Category listing URL
        category_id: Database category ID
        max_products: Maximum products to scrape
        
    Returns:
        dict: Summary of scraping results
    """
    try:
        logger.info(f"Starting category scrape: {category_url}")
        
        # 1. Get product URLs from listing page
        with FlipkartScraper(headless=True) as scraper:
            products = scraper.scrape_category(category_url, max_products)
        
        # 2. Queue individual scraping tasks
        # Technology: Task chaining
        # Why: Parallel execution, better error handling
        task_ids = []
        
        for product_data in products:
            # For each product, queue a scraping task
            # Technology: apply_async (async task execution)
            # Why: Returns immediately, doesn't block
            task = scrape_product_task.apply_async(
                args=[product_data['url'], category_id],
                countdown=5  # Delay 5 seconds between tasks (rate limiting)
            )
            task_ids.append(task.id)
        
        logger.info(f"Queued {len(task_ids)} product scraping tasks")
        
        return {
            "status": "success",
            "category_url": category_url,
            "products_queued": len(task_ids),
            "task_ids": task_ids
        }
        
    except Exception as e:
        logger.error(f"Category scrape failed: {e}", exc_info=True)
        raise self.retry(exc=e, countdown=120)


@celery_app.task
def scrape_all_categories():
    """
    Scrape all active categories.
    
    Technology: Periodic task (runs on schedule)
    Why: Keep all product data fresh
    
    This is called by Celery Beat every 6 hours.
    """
    try:
        logger.info("Starting scrape_all_categories task")
        
        # Get all categories from database
        with get_db_session() as db:
            categories = db.query(Category).all()
        
        if not categories:
            logger.warning("No categories found in database")
            return {"status": "no_categories"}
        
        # For each category, queue a category scraping task
        results = []
        for category in categories:
            # You would need to have category.url field
            # For now, we'll scrape products that already exist
            
            # Get products in this category
            with get_db_session() as db:
                products = db.query(Product).filter(
                    Product.category_id == category.id
                ).limit(50).all()  # Limit to 50 products per category
            
            # Queue scraping tasks for each product
            for product in products:
                task = scrape_product_task.apply_async(
                    args=[product.url, category.id],
                    countdown=10  # Spread out requests
                )
                results.append(task.id)
        
        logger.info(f"Queued {len(results)} product refresh tasks")
        
        return {
            "status": "success",
            "categories_processed": len(categories),
            "tasks_queued": len(results)
        }
        
    except Exception as e:
        logger.error(f"scrape_all_categories failed: {e}", exc_info=True)
        return {"status": "failed", "error": str(e)}


# ============================================================================
# MAINTENANCE TASKS
# ============================================================================

@celery_app.task
def cleanup_old_price_history(days_to_keep: int = 90):
    """
    Delete old price history records.
    
    Technology: Database cleanup task
    Why: Prevent database from growing indefinitely
    
    Args:
        days_to_keep: Keep records from last N days
        
    Returns:
        dict: Number of records deleted
    """
    try:
        logger.info(f"Cleaning up price history older than {days_to_keep} days")
        
        # Calculate cutoff date
        cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
        
        with get_db_session() as db:
            # Delete old records
            # Technology: SQLAlchemy bulk delete
            # Why: Faster than deleting one by one
            deleted_count = db.query(PriceHistory).filter(
                PriceHistory.scraped_at < cutoff_date
            ).delete()
            
            db.commit()
        
        logger.info(f"Deleted {deleted_count} old price history records")
        
        return {
            "status": "success",
            "deleted_count": deleted_count,
            "cutoff_date": cutoff_date.isoformat()
        }
        
    except Exception as e:
        logger.error(f"Cleanup failed: {e}", exc_info=True)
        return {"status": "failed", "error": str(e)}


@celery_app.task
def health_check_task():
    """
    Periodic health check.
    
    Technology: Monitoring task
    Why: Ensure system is working
    
    Checks:
    - Database connection
    - Redis connection
    - Worker count
    
    Returns:
        dict: Health status
    """
    try:
        health = {
            "timestamp": datetime.utcnow().isoformat(),
            "database": False,
            "redis": False,
            "workers": 0
        }
        
        # Check database
        try:
            from models import check_db_connection
            health["database"] = check_db_connection()
        except Exception as e:
            logger.error(f"Database check failed: {e}")
        
        # Check Redis
        try:
            from redis import Redis
            from config import settings
            redis_client = Redis.from_url(settings.REDIS_URL)
            redis_client.ping()
            health["redis"] = True
        except Exception as e:
            logger.error(f"Redis check failed: {e}")
        
        # Check workers
        try:
            inspect = celery_app.control.inspect()
            active_workers = inspect.active()
            if active_workers:
                health["workers"] = len(active_workers)
        except Exception as e:
            logger.error(f"Worker check failed: {e}")
        
        # Overall status
        health["status"] = "healthy" if all([
            health["database"],
            health["redis"],
            health["workers"] > 0
        ]) else "unhealthy"
        
        logger.info(f"Health check: {health['status']}")
        
        return health
        
    except Exception as e:
        logger.error(f"Health check failed: {e}", exc_info=True)
        return {
            "status": "failed",
            "error": str(e)
        }


# ============================================================================
# UTILITY TASKS
# ============================================================================

@celery_app.task
def test_task(x: int, y: int):
    """
    Simple test task for debugging.
    
    Technology: Basic Celery task
    Why: Verify Celery is working
    
    Usage:
        from workers.tasks import test_task
        result = test_task.delay(4, 5)
        print(result.get())  # Should print 9
    """
    result = x + y
    logger.info(f"Test task: {x} + {y} = {result}")
    return result


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
Trigger tasks from Python code:

# Import tasks
from workers.tasks import scrape_product_task, test_task

# 1. Simple test task
task = test_task.delay(4, 5)
print(f"Task ID: {task.id}")
print(f"Status: {task.status}")
print(f"Result: {task.get()}")  # Blocks until complete

# 2. Scrape product
task = scrape_product_task.delay(
    url="https://www.flipkart.com/apple-iphone-15/p/...",
    category_id=1
)
print(f"Task ID: {task.id}")

# Check status (non-blocking)
print(task.status)  # PENDING, STARTED, SUCCESS, FAILURE, RETRY

# Get result (blocking, with timeout)
try:
    result = task.get(timeout=300)  # Wait max 5 minutes
    print(f"Success: {result}")
except Exception as e:
    print(f"Failed: {e}")

# 3. Scrape with delay
from datetime import datetime, timedelta

# Execute after 1 hour
eta = datetime.utcnow() + timedelta(hours=1)
task = scrape_product_task.apply_async(
    args=["https://flipkart.com/product", 1],
    eta=eta
)

# Execute after 60 seconds
task = scrape_product_task.apply_async(
    args=["https://flipkart.com/product", 1],
    countdown=60
)


Trigger from API:

# In api/routes.py
from workers.tasks import scrape_product_task

@app.post("/scrape")
def trigger_scrape(url: str, category_id: int):
    # Queue task
    task = scrape_product_task.delay(url, category_id)
    
    return {
        "task_id": task.id,
        "status": "queued"
    }

@app.get("/task/{task_id}")
def get_task_status(task_id: str):
    # Check task status
    task = scrape_product_task.AsyncResult(task_id)
    
    return {
        "task_id": task_id,
        "status": task.status,
        "result": task.result if task.successful() else None
    }
"""
