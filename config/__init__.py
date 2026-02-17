"""
config/__init__.py

Makes config a Python package and provides easy imports.

Technology: Python package system
Why: Allows "from config import settings" instead of "from config.settings import settings"
"""

from .settings import settings, get_database_url, get_async_database_url

__all__ = ["settings", "get_database_url", "get_async_database_url"]
