"""
utils/cache.py

Redis caching utilities for API responses.

Technology: Redis with redis-py client
Why caching:
- Reduce database load (70-80% reduction)
- Faster response times (sub-millisecond vs 10-50ms)
- Better user experience
- Handle traffic spikes

Why Redis:
- In-memory = extremely fast
- Built-in expiration (TTL)
- Simple key-value model
- Supports various data types

Alternative caching solutions:
- Memcached: Similar to Redis, simpler, no persistence
- Database cache: Slower, but no extra service
- File cache: Simple but not scalable
"""

import redis
import json
from functools import wraps
from typing import Any, Optional, Callable
import hashlib
import logging

from config import settings

# ============================================================================
# LOGGING
# ============================================================================

logger = logging.getLogger(__name__)


# ============================================================================
# REDIS CLIENT
# ============================================================================

# Create Redis client
# Technology: redis-py (Python Redis client)
# Why: Official Python client, well-maintained
# Alternative: aioredis (async), redis-om (ORM-like)

try:
    redis_client = redis.from_url(
        settings.REDIS_URL,
        
        # Decode responses from bytes to str
        # Technology: decode_responses=True
        # Why: Get strings instead of b'string'
        decode_responses=True,
        
        # Connection pool settings
        # Technology: Connection pooling
        # Why: Reuse connections (faster)
        max_connections=50,
        
        # Socket timeout
        # Why: Don't hang forever on slow Redis
        socket_timeout=5,
        socket_connect_timeout=5,
        
        # Health check
        # Technology: health_check_interval
        # Why: Auto-reconnect if connection drops
        health_check_interval=30
    )
    
    # Test connection
    redis_client.ping()
    logger.info("Redis connection successful")
    
except redis.ConnectionError as e:
    logger.error(f"Redis connection failed: {e}")
    redis_client = None
except Exception as e:
    logger.error(f"Redis initialization error: {e}")
    redis_client = None


def get_redis_client() -> Optional[redis.Redis]:
    """
    Get Redis client instance.
    
    Technology: Singleton pattern
    Why: Reuse single connection pool
    
    Returns:
        Redis client or None if connection failed
    """
    return redis_client


# ============================================================================
# CACHE KEY GENERATION
# ============================================================================

def generate_cache_key(prefix: str, *args, **kwargs) -> str:
    """
    Generate cache key from function arguments.
    
    Technology: MD5 hashing
    Why: Unique key for each combination of arguments
    
    Args:
        prefix: Key prefix (e.g., "products", "categories")
        *args: Positional arguments
        **kwargs: Keyword arguments
        
    Returns:
        Cache key string
        
    Example:
        generate_cache_key("products", skip=0, limit=10)
        → "products:abc123def456"
    """
    # Create string from arguments
    # Technology: JSON serialization
    # Why: Convert complex objects to strings
    key_data = {
        "args": args,
        "kwargs": kwargs
    }
    key_string = json.dumps(key_data, sort_keys=True)
    
    # Hash the string
    # Technology: MD5 hash
    # Why: Short, unique identifier
    # Alternative: SHA256 (more secure but longer)
    key_hash = hashlib.md5(key_string.encode()).hexdigest()
    
    # Combine prefix and hash
    cache_key = f"{prefix}:{key_hash}"
    
    return cache_key


# ============================================================================
# CACHING DECORATOR
# ============================================================================

def cache_response(ttl: int = 900, prefix: str = None):
    """
    Decorator to cache function results in Redis.
    
    Technology: Python decorator with functools.wraps
    Why: Transparent caching without modifying function code
    
    Args:
        ttl: Time to live in seconds (default: 15 minutes)
        prefix: Cache key prefix (default: function name)
        
    Usage:
        @cache_response(ttl=300)
        def get_products():
            return db.query(Product).all()
            
    How it works:
    1. Check if result in cache → return it
    2. If not in cache → call function
    3. Store result in cache with TTL
    4. Return result
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            # Skip caching if Redis unavailable
            if redis_client is None:
                logger.warning("Redis unavailable, executing without cache")
                return func(*args, **kwargs)
            
            # Generate cache key
            key_prefix = prefix or f"{func.__module__}.{func.__name__}"
            cache_key = generate_cache_key(key_prefix, *args, **kwargs)
            
            try:
                # Try to get from cache
                # Technology: Redis GET command
                # Why: O(1) lookup, very fast
                cached_value = redis_client.get(cache_key)
                
                if cached_value is not None:
                    # Cache hit!
                    logger.debug(f"Cache HIT: {cache_key}")
                    
                    # Deserialize JSON
                    # Technology: JSON deserialization
                    # Why: Redis stores strings, convert back to Python objects
                    return json.loads(cached_value)
                
                # Cache miss - execute function
                logger.debug(f"Cache MISS: {cache_key}")
                result = func(*args, **kwargs)
                
                # Store in cache
                # Technology: Redis SETEX (SET with EXpiration)
                # Why: Set key and TTL in one atomic operation
                redis_client.setex(
                    cache_key,
                    ttl,
                    json.dumps(result)
                )
                
                logger.debug(f"Cached result for {ttl}s: {cache_key}")
                
                return result
                
            except redis.RedisError as e:
                # Redis error - log and continue without cache
                logger.error(f"Redis error: {e}")
                return func(*args, **kwargs)
                
            except json.JSONDecodeError as e:
                # JSON error - invalid cached data
                logger.error(f"JSON decode error for {cache_key}: {e}")
                # Delete invalid cache entry
                redis_client.delete(cache_key)
                # Execute function fresh
                return func(*args, **kwargs)
                
        return wrapper
    return decorator


# ============================================================================
# CACHE MANAGEMENT
# ============================================================================

def clear_cache(pattern: str = "*") -> int:
    """
    Clear cache keys matching pattern.
    
    Technology: Redis SCAN + DELETE
    Why: Clear cache when data changes
    
    Args:
        pattern: Key pattern (e.g., "products:*")
        
    Returns:
        Number of keys deleted
        
    Examples:
        clear_cache("products:*")  # Clear all product caches
        clear_cache("*")            # Clear everything (dangerous!)
    """
    if redis_client is None:
        logger.warning("Redis unavailable, cannot clear cache")
        return 0
    
    try:
        deleted_count = 0
        
        # Find all matching keys
        # Technology: Redis SCAN (not KEYS - safer)
        # Why: KEYS blocks Redis, SCAN is incremental
        for key in redis_client.scan_iter(match=pattern):
            redis_client.delete(key)
            deleted_count += 1
        
        logger.info(f"Cleared {deleted_count} cache keys matching: {pattern}")
        return deleted_count
        
    except redis.RedisError as e:
        logger.error(f"Failed to clear cache: {e}")
        return 0


def invalidate_product_cache(product_id: int = None):
    """
    Invalidate product-related caches.
    
    Technology: Cache invalidation pattern
    Why: Clear stale data when products updated
    
    Args:
        product_id: Specific product ID (None = clear all)
        
    Use case:
        After scraping new product data, clear cache
        so users see fresh data
    """
    patterns = [
        "api.routes.get_products:*",  # Product list cache
        "api.routes.search_products:*",  # Search cache
    ]
    
    if product_id:
        patterns.append(f"api.routes.get_product:*{product_id}*")
    else:
        patterns.append("api.routes.get_product:*")
    
    total_deleted = 0
    for pattern in patterns:
        total_deleted += clear_cache(pattern)
    
    logger.info(f"Invalidated {total_deleted} product cache entries")
    return total_deleted


def get_cache_stats() -> dict:
    """
    Get cache statistics.
    
    Technology: Redis INFO command
    Why: Monitor cache performance
    
    Returns:
        dict: Cache statistics
        
    Metrics:
    - Total keys
    - Memory usage
    - Hit rate
    - Evictions
    """
    if redis_client is None:
        return {"error": "Redis unavailable"}
    
    try:
        # Get Redis info
        # Technology: Redis INFO command
        # Why: Server statistics
        info = redis_client.info()
        
        # Calculate hit rate
        # Technology: Redis stats
        # Why: Measure cache effectiveness
        hits = info.get('keyspace_hits', 0)
        misses = info.get('keyspace_misses', 0)
        total_requests = hits + misses
        hit_rate = (hits / total_requests * 100) if total_requests > 0 else 0
        
        stats = {
            "keys": info.get('db0', {}).get('keys', 0),
            "memory_used_mb": round(info.get('used_memory', 0) / 1024 / 1024, 2),
            "hits": hits,
            "misses": misses,
            "hit_rate_percent": round(hit_rate, 2),
            "evicted_keys": info.get('evicted_keys', 0),
            "connected_clients": info.get('connected_clients', 0),
        }
        
        return stats
        
    except redis.RedisError as e:
        logger.error(f"Failed to get cache stats: {e}")
        return {"error": str(e)}


# ============================================================================
# ADVANCED CACHING PATTERNS
# ============================================================================

class CacheAside:
    """
    Cache-aside pattern implementation.
    
    Technology: Cache-aside (lazy loading)
    Why: Load data only when needed
    
    Pattern:
    1. Check cache
    2. If miss, load from database
    3. Store in cache
    4. Return data
    
    Alternative patterns:
    - Write-through: Update cache on every write (slower writes)
    - Write-behind: Queue writes (complex, data loss risk)
    """
    
    def __init__(self, prefix: str, ttl: int = 900):
        self.prefix = prefix
        self.ttl = ttl
    
    def get(self, key: str, load_func: Callable) -> Any:
        """
        Get from cache or load with function.
        
        Args:
            key: Cache key
            load_func: Function to load data if cache miss
            
        Returns:
            Cached or freshly loaded data
        """
        if redis_client is None:
            return load_func()
        
        cache_key = f"{self.prefix}:{key}"
        
        try:
            # Check cache
            cached = redis_client.get(cache_key)
            if cached:
                return json.loads(cached)
            
            # Cache miss - load data
            data = load_func()
            
            # Store in cache
            redis_client.setex(cache_key, self.ttl, json.dumps(data))
            
            return data
            
        except Exception as e:
            logger.error(f"Cache-aside error: {e}")
            return load_func()


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
# 1. Basic decorator usage
from utils.cache import cache_response

@cache_response(ttl=300)
def get_expensive_data():
    # This function result will be cached for 5 minutes
    return expensive_database_query()

# First call: Executes function, stores in cache
result1 = get_expensive_data()  # Takes 1 second

# Second call: Returns from cache
result2 = get_expensive_data()  # Takes 1 millisecond!


# 2. Custom cache key prefix
@cache_response(ttl=600, prefix="my_custom_prefix")
def get_user_data(user_id: int):
    return db.query(User).filter(User.id == user_id).first()


# 3. Clear cache after update
def update_product(product_id: int, new_price: float):
    # Update database
    product.price = new_price
    db.commit()
    
    # Clear cache
    invalidate_product_cache(product_id)


# 4. Check cache stats
from utils.cache import get_cache_stats

stats = get_cache_stats()
print(f"Hit rate: {stats['hit_rate_percent']}%")


# 5. Cache-aside pattern
cache = CacheAside(prefix="users", ttl=300)

def load_user_from_db(user_id):
    return db.query(User).filter(User.id == user_id).first()

user = cache.get(key="123", load_func=lambda: load_user_from_db(123))
"""
