"""
api/routes.py - API Routes with detailed technology explanations
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from models import get_db, Product, Category, PriceHistory
from pydantic import BaseModel

# Technology: Pydantic BaseModel for request/response validation
class ProductResponse(BaseModel):
    id: int
    name: str
    current_price: float
    rating: Optional[float]
    url: str
    
    class Config:
        from_attributes = True  # Allow ORM objects

# Create routers
products_router = APIRouter()
categories_router = APIRouter()
scrape_router = APIRouter()

@products_router.get("/", response_model=List[ProductResponse])
def get_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    Get products with pagination.
    
    Technology: FastAPI with SQLAlchemy ORM
    Why pagination: Limit data transfer, better performance
    """
    products = db.query(Product).offset(skip).limit(limit).all()
    return products

@products_router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    """Get single product by ID."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@products_router.get("/search/")
def search_products(
    q: str = Query(..., min_length=2),
    db: Session = Depends(get_db)
):
    """
    Search products by name.
    
    Technology: SQL ILIKE (case-insensitive pattern matching)
    Why: Full-text search without additional setup
    """
    products = db.query(Product).filter(
        Product.name.ilike(f"%{q}%")
    ).limit(20).all()
    return products

@categories_router.get("/")
def get_categories(db: Session = Depends(get_db)):
    """Get all categories."""
    return db.query(Category).all()
