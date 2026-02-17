# E-Commerce Scraper - Complete Implementation Guide

## 📚 Project Overview

This project is a **production-ready web scraping system** that:
- Scrapes e-commerce sites (Flipkart, Amazon)
- Stores product data in PostgreSQL
- Tracks price history over time
- Serves data via REST API
- Runs background scraping jobs
- Implements caching for performance

## 🎯 Technology Stack Summary

### Why Each Technology Was Chosen

| Technology | Purpose | Reason for Choice |
|------------|---------|-------------------|
| **FastAPI** | Web framework | Auto API docs, async support, type validation |
| **PostgreSQL** | Database | ACID compliance, time-series data, relational integrity |
| **Redis** | Cache + Broker | Sub-millisecond latency, pub/sub for Celery |
| **Celery** | Task queue | Async processing, distributed workers |
| **Selenium** | Browser automation | Handle JavaScript-rendered pages |
| **undetected-chromedriver** | Bot bypass | Avoid anti-bot detection |
| **BeautifulSoup** | HTML parsing | Intuitive API for extracting data |
| **SQLAlchemy** | ORM | Database-agnostic, prevents SQL injection |
| **Docker** | Containerization | Consistent environments, easy deployment |
| **Pydantic** | Validation | Type-safe configuration, request validation |

## 🚀 Quick Start (3 commands)

```bash
# 1. Clone and navigate
git clone <repo> && cd ecommerce-scraper

# 2. Copy environment file
cp .env.example .env

# 3. Start everything with Docker
docker-compose up -d
```

**That's it!** Visit http://localhost:8000/docs for API documentation.

## 📖 Detailed Setup Guide

### Prerequisites

```bash
# Required
- Docker & Docker Compose (recommended)
  OR
- Python 3.10+
- PostgreSQL 13+
- Redis 6+

# Check versions
docker --version
docker-compose --version
python --version
```

### Option 1: Docker Setup (Recommended)

**Technology: Docker Compose**  
**Why: One command deploys entire stack**

```bash
# Create .env file
cp .env.example .env

# Edit .env if needed (defaults work for Docker)
nano .env

# Start all services
docker-compose up -d

# Services started:
# - PostgreSQL (port 5432)
# - Redis (port 6379)
# - FastAPI (port 8000)
# - Celery Worker
# - Celery Beat (scheduler)
# - Flower (port 5555) - Task monitor

# View logs
docker-compose logs -f app

# Access API docs
open http://localhost:8000/docs

# Monitor Celery tasks
open http://localhost:5555
```

### Option 2: Local Development Setup

**Technology: Python virtual environment**  
**Why: Isolated dependencies, no conflicts**

```bash
# Create virtual environment
# Technology: venv module
# Why: Isolate project dependencies
python -m venv venv

# Activate (Linux/Mac)
source venv/bin/activate

# Activate (Windows)
venv\Scripts\activate

# Install dependencies
# Technology: pip
# Why: Python package installer
pip install -r requirements.txt

# Start PostgreSQL
# Technology: PostgreSQL server
# Why: Main database
sudo service postgresql start

# Create database
createdb ecommerce

# Start Redis
# Technology: Redis server
# Why: Cache + message broker
redis-server

# Initialize database
# Technology: SQLAlchemy
# Why: Create tables
python -c "from models import init_db; init_db()"

# Start API server (Terminal 1)
# Technology: Uvicorn ASGI server
# Why: Production-grade async server
uvicorn api.main:app --reload --port 8000

# Start Celery worker (Terminal 2)
# Technology: Celery
# Why: Process background tasks
celery -A workers.celery_app worker --loglevel=info

# Start Celery beat (Terminal 3)
# Technology: Celery Beat
# Why: Schedule periodic tasks
celery -A workers.celery_app beat --loglevel=info

# Start Flower (Terminal 4 - Optional)
# Technology: Flower web UI
# Why: Monitor Celery tasks
celery -A workers.celery_app flower --port=5555
```

## 🏗️ Architecture Deep Dive

### System Components

```
┌──────────────┐
│   Browser    │ ← User accesses API docs
└──────┬───────┘
       │ HTTP
       ▼
┌──────────────┐     ┌──────────────┐
│   FastAPI    │────▶│ PostgreSQL   │
│   (Port 8000)│     │  (Port 5432) │
└──────┬───────┘     └──────────────┘
       │
       │ Cache
       ▼
┌──────────────┐     ┌──────────────┐
│    Redis     │◀────│   Celery     │
│  (Port 6379) │     │   Worker     │
└──────────────┘     └──────┬───────┘
                            │
                            ▼
                     ┌──────────────┐
                     │   Selenium   │
                     │   Scraper    │
                     └──────────────┘
```

### Data Flow

1. **API Request** → FastAPI receives request
2. **Cache Check** → Redis lookup (if cached, return)
3. **Database Query** → PostgreSQL fetch (if not cached)
4. **Cache Store** → Redis store result
5. **Response** → JSON returned to client

**Background Scraping:**

1. **Celery Beat** → Triggers task every 6 hours
2. **Task Queue** → Redis stores task
3. **Celery Worker** → Picks up task
4. **Selenium** → Scrapes website
5. **Database** → Stores product data
6. **Price History** → Records price change

## 📂 Project Structure Explanation

```
ecommerce-scraper/
│
├── api/                    # FastAPI application
│   ├── main.py            # App entry, middleware, CORS
│   ├── routes.py          # API endpoints
│   └── dependencies.py    # Dependency injection
│
├── models/                # Database layer
│   ├── database.py        # DB connection, session mgmt
│   └── schemas.py         # SQLAlchemy models
│
├── scrapers/              # Web scraping
│   ├── base_scraper.py    # Abstract base class
│   ├── flipkart_scraper.py # Flipkart implementation
│   └── utils.py           # Helper functions
│
├── workers/               # Background jobs
│   ├── celery_app.py      # Celery configuration
│   └── tasks.py           # Async tasks
│
├── utils/                 # Utilities
│   ├── cache.py           # Redis caching
│   ├── logger.py          # Logging setup
│   └── validators.py      # Data validation
│
├── config/                # Configuration
│   └── settings.py        # Environment settings
│
├── tests/                 # Test suite
│   ├── test_scrapers.py
│   ├── test_api.py
│   └── test_database.py
│
├── .env                   # Environment variables
├── requirements.txt       # Python dependencies
├── Dockerfile            # Docker image
├── docker-compose.yml    # Multi-container setup
└── README.md             # Documentation
```

## 🔍 How Each Technology Works

### 1. FastAPI (API Framework)

**File: `api/main.py`**

```python
# Why FastAPI?
# - Auto-generates OpenAPI docs
# - Type validation with Pydantic
# - Async support (handle 1000s of concurrent requests)
# - 2-3x faster than Flask

from fastapi import FastAPI

app = FastAPI(title="Price Tracker")

@app.get("/products")
async def get_products():
    # Async = non-blocking
    # Can handle other requests while waiting for DB
    return {"products": [...]}
```

**Access API docs:** http://localhost:8000/docs

### 2. PostgreSQL (Database)

**File: `models/schemas.py`**

```python
# Why PostgreSQL?
# - ACID compliance (data integrity)
# - Excellent for time-series (price history)
# - Advanced indexing (fast queries)
# - JSON support (flexible data)

class Product(Base):
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(500))
    current_price = Column(DECIMAL(10, 2))  # Exact precision
    
    # Index for fast lookups
    __table_args__ = (
        Index('idx_name', 'name'),
    )
```

**View data:**
```bash
docker-compose exec db psql -U postgres -d ecommerce
SELECT * FROM products LIMIT 5;
```

### 3. Redis (Caching)

**File: `utils/cache.py`**

```python
# Why Redis?
# - In-memory = sub-millisecond latency
# - Reduces database load by 70-80%
# - Built-in expiration (TTL)

import redis

redis_client = redis.from_url("redis://localhost:6379")

# Cache API response for 15 minutes
redis_client.setex("products:all", 900, json.dumps(products))

# Get from cache
cached = redis_client.get("products:all")
```

**Monitor cache:**
```bash
redis-cli
KEYS *
TTL products:all
```

### 4. Celery (Background Jobs)

**File: `workers/tasks.py`**

```python
# Why Celery?
# - Long-running tasks don't block API
# - Distributed (multiple workers)
# - Retry logic
# - Scheduled tasks

@celery_app.task(max_retries=3)
def scrape_product(url):
    # This runs in background
    # API returns immediately
    data = scraper.scrape(url)
    save_to_db(data)
```

**Trigger task:**
```python
# From API
scrape_product.delay(url)  # Returns immediately
```

### 5. Selenium (Web Scraping)

**File: `scrapers/flipkart_scraper.py`**

```python
# Why Selenium?
# - Handles JavaScript-rendered pages
# - Simulates real browser
# - Can interact with page (click, scroll)

from selenium import webdriver

driver = webdriver.Chrome()
driver.get("https://flipkart.com/product/...")

# Wait for JavaScript to load content
WebDriverWait(driver, 10).until(
    EC.presence_of_element_located((By.CLASS_NAME, "price"))
)

price = driver.find_element(By.CLASS_NAME, "price").text
```

### 6. Docker (Containerization)

**File: `docker-compose.yml`**

```yaml
# Why Docker?
# - Consistent environments (works everywhere)
# - Easy deployment
# - Isolated services
# - Scalable

services:
  app:
    build: .
    ports:
      - "8000:8000"
    depends_on:
      - db
      - redis
```

**Scale workers:**
```bash
docker-compose up -d --scale worker=3
```

## 🧪 Testing the Application

### Manual API Testing

```bash
# List products
curl http://localhost:8000/products

# Get specific product
curl http://localhost:8000/products/1

# Search products
curl "http://localhost:8000/products/search?q=laptop"

# Get price history
curl http://localhost:8000/products/1/price-history

# Trigger scrape (manual)
curl -X POST http://localhost:8000/scrape \
  -H "Content-Type: application/json" \
  -d '{"url": "https://flipkart.com/...", "category_id": 1}'
```

### Run Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio httpx

# Run all tests
pytest

# Run with coverage
pytest --cov=.

# Run specific test file
pytest tests/test_api.py -v
```

## 🚨 Common Issues & Solutions

### Issue 1: Port Already in Use

```bash
# Error: Port 8000 already in use

# Solution: Find and kill process
lsof -i :8000
kill -9 <PID>

# Or use different port
uvicorn api.main:app --port 8001
```

### Issue 2: Database Connection Failed

```bash
# Error: could not connect to server

# Check PostgreSQL is running
docker-compose ps

# View logs
docker-compose logs db

# Restart database
docker-compose restart db
```

### Issue 3: Selenium Can't Find Elements

```bash
# Error: NoSuchElementException

# Solutions:
# 1. Add wait (Flipkart uses JavaScript)
WebDriverWait(driver, 20).until(...)

# 2. Check if selector changed
driver.save_screenshot("debug.png")

# 3. Disable headless (see what browser sees)
scraper = FlipkartScraper(headless=False)
```

### Issue 4: Celery Worker Not Processing

```bash
# Check worker is running
docker-compose ps

# View worker logs
docker-compose logs -f worker

# Restart worker
docker-compose restart worker

# Check Redis connection
redis-cli ping
```

## 📊 Monitoring & Debugging

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f app
docker-compose logs -f worker

# Last 100 lines
docker-compose logs --tail=100 app
```

### Database Queries

```bash
# Access database
docker-compose exec db psql -U postgres -d ecommerce

# Useful queries
SELECT COUNT(*) FROM products;
SELECT * FROM products ORDER BY id DESC LIMIT 5;
SELECT * FROM price_history WHERE product_id = 1;
```

### Redis Inspection

```bash
# Access Redis CLI
docker-compose exec redis redis-cli

# View all keys
KEYS *

# Get cache value
GET products:1

# Check TTL (time to live)
TTL products:1
```

### Celery Monitoring (Flower)

- Visit: http://localhost:5555
- See: Active tasks, worker status, task history
- Useful for: Debugging failed tasks

## 🎯 Next Steps

### Add More Sites

1. Create new scraper (e.g., `amazon_scraper.py`)
2. Inherit from `BaseScraper`
3. Implement site-specific selectors
4. Register in `workers/tasks.py`

### Add Authentication

```python
# Install
pip install python-jose[cryptography] passlib[bcrypt]

# Add to settings.py
SECRET_KEY = "your-secret-key"

# Create User model, JWT tokens
```

### Deploy to Production

```bash
# Use production settings
export ENVIRONMENT=production

# Disable debug mode
export DEBUG=False

# Use stronger secrets
export SECRET_KEY=$(openssl rand -hex 32)

# Deploy with Docker
docker-compose -f docker-compose.prod.yml up -d
```

## 📚 Additional Resources

- **FastAPI Docs:** https://fastapi.tiangolo.com
- **Celery Docs:** https://docs.celeryproject.org
- **Selenium Docs:** https://selenium-python.readthedocs.io
- **PostgreSQL Docs:** https://www.postgresql.org/docs/
- **Redis Docs:** https://redis.io/docs/

## 🤝 Contributing

1. Fork repository
2. Create feature branch
3. Add tests
4. Submit pull request

---

**Remember:** This project demonstrates real-world production practices. Every technology choice is documented and justified. Use this as a learning resource and template for your own projects!
