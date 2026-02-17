"""
models/schemas.py

Database models using SQLAlchemy ORM.

Technology: SQLAlchemy 2.0 (declarative mapping)
Why SQLAlchemy:
- Database-agnostic (can switch from PostgreSQL to MySQL easily)
- Prevents SQL injection through parameterized queries
- Pythonic API (no raw SQL strings scattered in code)
- Automatic relationship management

Alternative: Raw SQL with psycopg2
- Pro: More control, potentially faster
- Con: More code, easy to make security mistakes, harder to maintain

Design decisions:
- Using Integer primary keys (auto-incrementing)
- TEXT for URLs (can be very long)
- DECIMAL for prices (exact precision, unlike FLOAT)
- Timestamps with timezone awareness
- Indexes on frequently queried columns
"""

from sqlalchemy import (
    Column, Integer, String, Text, DECIMAL, Boolean, 
    DateTime, ForeignKey, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime

# ============================================================================
# BASE CLASS
# ============================================================================

# Create base class for all models
# Technology: SQLAlchemy declarative_base
# Why: All models inherit from this, provides ORM functionality
Base = declarative_base()


# ============================================================================
# CATEGORY MODEL
# ============================================================================

class Category(Base):
    """
    Product categories (e.g., Electronics, Laptops, Smartphones).
    
    Table design:
    - Small table (< 100 rows typically)
    - Rarely updated
    - Frequently joined with products
    
    Technology: SQLAlchemy ORM Model
    Why separate categories table: Normalization, avoid duplicate strings
    Alternative: Store category as string in products (denormalized, faster but redundant)
    """
    
    __tablename__ = "categories"
    
    # Primary key
    # Technology: Integer with SERIAL (auto-increment)
    # Why: Faster joins than UUIDs, sufficient for small table
    id = Column(Integer, primary_key=True, index=True)
    
    # Category name (e.g., "Laptops")
    # Why String(100): Category names are short
    # Why nullable=False: Every category must have a name
    # Why unique: Prevent duplicate categories
    name = Column(String(100), nullable=False, unique=True)
    
    # Optional description
    # Why Text: Can be long (no length limit)
    # Why nullable=True: Description is optional
    description = Column(Text, nullable=True)
    
    # Timestamps
    # Technology: func.now() - Database-side timestamp
    # Why: Consistent timezone handling, accurate even if Python server time is wrong
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    # Technology: SQLAlchemy relationship (ORM magic)
    # Why: Access category.products to get all products in this category
    # lazy="dynamic": Query products on-demand (not loaded automatically)
    # back_populates: Bidirectional relationship
    products = relationship("Product", back_populates="category", lazy="dynamic")
    
    def __repr__(self):
        """
        String representation for debugging.
        
        Why: Helpful in logs and Python shell
        """
        return f"<Category(id={self.id}, name='{self.name}')>"


# ============================================================================
# PRODUCT MODEL
# ============================================================================

class Product(Base):
    """
    Main product information.
    
    Table design:
    - Large table (thousands to millions of rows)
    - Frequently updated (prices change)
    - Most queries involve this table
    
    Indexes:
    - Primary key (id) - automatic
    - category_id - for filtering by category
    - name - for search functionality
    - url - for preventing duplicates
    
    Technology: SQLAlchemy ORM Model
    Why: Core entity, contains current state of product
    """
    
    __tablename__ = "products"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Product name
    # Why String(500): Product names can be long (e.g., with specifications)
    # Example: "Apple MacBook Pro 16-inch M3 Max 2023 with 32GB RAM..."
    name = Column(String(500), nullable=False)
    
    # Foreign key to categories table
    # Technology: ForeignKey constraint
    # Why: Referential integrity (can't have product with non-existent category)
    # ondelete="CASCADE": If category deleted, delete its products too
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="CASCADE"))
    
    # Product URL (unique identifier from website)
    # Why TEXT: URLs can exceed 255 characters
    # Why unique: Same product shouldn't be scraped twice
    # Why index: Fast lookups when checking if product exists
    url = Column(Text, nullable=False, unique=True, index=True)
    
    # Product image URL
    # Why nullable: Some products might not have images
    image_url = Column(Text, nullable=True)
    
    # Current price
    # Technology: DECIMAL(10, 2)
    # Why DECIMAL not FLOAT: Exact precision for money (no rounding errors)
    # (10, 2) means: max 10 digits, 2 after decimal point (max: 99,999,999.99)
    current_price = Column(DECIMAL(10, 2), nullable=True)
    
    # Original price (before discount)
    # Why separate field: Calculate discount percentage
    original_price = Column(DECIMAL(10, 2), nullable=True)
    
    # Product rating (e.g., 4.5 out of 5)
    # DECIMAL(3, 2) means: max 3 digits, 2 after decimal (max: 9.99)
    rating = Column(DECIMAL(3, 2), nullable=True)
    
    # Number of reviews
    # Why Integer: Count of reviews (e.g., 1234)
    # Why useful: High review count = more reliable rating
    review_count = Column(Integer, nullable=True, default=0)
    
    # Availability status
    # Why Boolean: Simple in-stock / out-of-stock
    # Default True: Assume available unless proven otherwise
    availability = Column(Boolean, default=True, nullable=False)
    
    # Last scraped timestamp
    # Why: Know when data was last updated (freshness indicator)
    last_scraped = Column(DateTime(timezone=True), nullable=True)
    
    # Creation and update timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    # Technology: SQLAlchemy relationship
    # back_populates: Bidirectional relationship with Category
    category = relationship("Category", back_populates="products")
    
    # One-to-many with price history
    # cascade="all, delete-orphan": Delete price history when product deleted
    price_history = relationship(
        "PriceHistory", 
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="dynamic"
    )
    
    # Indexes for performance
    # Technology: SQLAlchemy Index
    # Why composite index: Optimize queries filtering by category and availability
    __table_args__ = (
        Index('idx_category_availability', 'category_id', 'availability'),
        Index('idx_name_search', 'name'),  # For full-text search
    )
    
    def __repr__(self):
        return f"<Product(id={self.id}, name='{self.name[:30]}...', price={self.current_price})>"
    
    @property
    def discount_percentage(self) -> float:
        """
        Calculate discount percentage.
        
        Technology: Python @property decorator
        Why: Computed field, not stored in database
        
        Returns:
            Discount percentage (0-100)
        """
        if self.original_price and self.current_price:
            if self.original_price > self.current_price:
                discount = ((self.original_price - self.current_price) / self.original_price) * 100
                return round(discount, 2)
        return 0.0


# ============================================================================
# PRICE HISTORY MODEL
# ============================================================================

class PriceHistory(Base):
    """
    Time-series data for price tracking.
    
    Table design:
    - Very large table (grows continuously)
    - Insert-heavy (new records every scrape)
    - Rarely updated (historical data)
    - Queries: Find price at specific time, plot price trends
    
    Optimization:
    - Composite index on (product_id, scraped_at)
    - Partition by time (for very large datasets) - advanced
    
    Technology: SQLAlchemy ORM Model
    Why separate table: Store historical data without modifying Product table
    Alternative: JSON array in Product table (simpler but poor query performance)
    """
    
    __tablename__ = "price_history"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key to products table
    # Why indexed: Most queries filter by product_id
    # ondelete="CASCADE": Delete history when product deleted
    product_id = Column(
        Integer, 
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Price at this point in time
    # Why NOT NULL: Every history record must have a price
    price = Column(DECIMAL(10, 2), nullable=False)
    
    # When this price was observed
    # Technology: DateTime with timezone
    # Why timezone=True: Handle users in different timezones
    # Why server_default: Use database time (consistent across app servers)
    scraped_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationship
    product = relationship("Product", back_populates="price_history")
    
    # Composite index for time-series queries
    # Technology: SQLAlchemy Index
    # Why: Optimize queries like "Get price history for product X between dates Y and Z"
    # DESC on scraped_at: Most common query is recent prices first
    __table_args__ = (
        Index('idx_product_time', 'product_id', 'scraped_at'),
    )
    
    def __repr__(self):
        return f"<PriceHistory(product_id={self.product_id}, price={self.price}, at={self.scraped_at})>"


# ============================================================================
# EXAMPLE QUERIES (for documentation)
# ============================================================================

"""
Common SQLAlchemy queries using these models:

# Create category
category = Category(name="Laptops", description="Laptop computers")
session.add(category)
session.commit()

# Create product
product = Product(
    name="MacBook Pro 16",
    category_id=category.id,
    url="https://example.com/product/123",
    current_price=2499.99,
    rating=4.8,
    review_count=1234
)
session.add(product)
session.commit()

# Add price history
history = PriceHistory(product_id=product.id, price=2499.99)
session.add(history)
session.commit()

# Query products by category
laptops = session.query(Product).filter(Product.category_id == 1).all()

# Query with relationship
laptops = session.query(Product).join(Category).filter(Category.name == "Laptops").all()

# Get price history for a product
history = session.query(PriceHistory).filter(
    PriceHistory.product_id == 1
).order_by(PriceHistory.scraped_at.desc()).limit(10).all()

# Search products by name
results = session.query(Product).filter(Product.name.ilike("%macbook%")).all()

# Get products with discount
discounted = session.query(Product).filter(
    Product.original_price > Product.current_price
).all()
"""
