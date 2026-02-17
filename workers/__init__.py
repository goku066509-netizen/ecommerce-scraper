"""
workers/__init__.py

Makes workers a Python package.
"""

from .celery_app import celery_app
from .tasks import scrape_product_task

__all__ = ["celery_app", "scrape_product_task"]
