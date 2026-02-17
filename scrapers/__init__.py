"""
scrapers/__init__.py

Makes scrapers a Python package.
"""

from .base_scraper import BaseScraper
from .flipkart_scraper import FlipkartScraper

__all__ = ["BaseScraper", "FlipkartScraper"]
