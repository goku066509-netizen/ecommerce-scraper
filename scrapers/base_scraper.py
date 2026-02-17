"""
scrapers/base_scraper.py

Base scraper class with common functionality.

Technology: Abstract Base Class (ABC)
Why: 
- Define common interface for all scrapers
- Reuse code (DRY principle)
- Enforce implementation of required methods
- Easier to add new site scrapers

Pattern: Template Method Pattern
- Base class defines workflow
- Subclasses implement site-specific details
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
import time
import random
import logging
from datetime import datetime

# Selenium imports
# Technology: Selenium WebDriver
# Why: Automate browser for JavaScript-rendered pages
# Alternative: requests + BeautifulSoup (only for static pages)
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, 
    NoSuchElementException,
    WebDriverException
)

# undetected_chromedriver: Bypass bot detection
# Technology: Modified ChromeDriver
# Why: Avoids Cloudflare, Distil Networks, and other anti-bot systems
# How: Patches ChromeDriver to hide automation indicators
import undetected_chromedriver as uc

# BeautifulSoup for HTML parsing
# Technology: bs4 (Beautiful Soup 4)
# Why: Easier to navigate HTML than Selenium's API
# Use case: Parse page source after Selenium loads it
from bs4 import BeautifulSoup

# Configuration
from config import settings

# ============================================================================
# LOGGING SETUP
# ============================================================================

logger = logging.getLogger(__name__)


# ============================================================================
# BASE SCRAPER CLASS
# ============================================================================

class BaseScraper(ABC):
    """
    Abstract base class for all scrapers.
    
    Technology: Python ABC (Abstract Base Class)
    Why:
    - Enforce consistent interface across scrapers
    - Share common functionality (delays, driver setup, error handling)
    - Easier testing (mock base class methods)
    
    Subclasses must implement:
    - scrape_product() - Extract data from single product page
    - scrape_category() - Extract products from category listing
    
    Common functionality provided:
    - Browser initialization
    - Random delays
    - User-Agent rotation
    - Error handling
    - Screenshot capture
    """
    
    def __init__(self, headless: bool = None):
        """
        Initialize scraper with browser driver.
        
        Technology: undetected_chromedriver
        Why not regular Selenium:
        - Regular ChromeDriver gets detected by:
          1. navigator.webdriver property (true for automation)
          2. Chrome DevTools Protocol detection
          3. Missing Chrome extensions
        - undetected_chromedriver patches these issues
        
        Alternative drivers:
        - Firefox (geckodriver): Less detected but slower
        - Playwright: Modern alternative, faster than Selenium
        
        Args:
            headless: Run browser without GUI (None = use settings)
        """
        self.headless = headless if headless is not None else settings.SELENIUM_HEADLESS
        self.driver = None
        self.wait = None  # WebDriverWait instance
        self._initialize_driver()
        
        logger.info(f"{self.__class__.__name__} initialized (headless={self.headless})")
    
    def _initialize_driver(self):
        """
        Set up Chrome driver with anti-detection measures.
        
        Technology Stack:
        - undetected_chromedriver: Bypass bot detection
        - Chrome Options: Configure browser behavior
        
        Anti-detection measures:
        1. User-Agent rotation
        2. Disable automation flags
        3. Randomize window size
        4. Enable images/JavaScript (appear real)
        
        Why these specific options:
        - --disable-blink-features=AutomationControlled: Hide automation
        - --disable-dev-shm-usage: Prevent crashes in Docker
        - --no-sandbox: Required in Docker containers
        """
        
        # Configure Chrome options
        # Technology: Chrome Options
        # Why: Control browser behavior, optimize performance
        options = uc.ChromeOptions()
        
        # Headless mode (no GUI)
        # Why: Faster, less memory, works in Docker
        # Con: Some sites detect headless mode
        if self.headless:
            options.add_argument('--headless=new')  # New headless mode (better)
        
        # Performance optimizations
        # Why: Faster scraping, less memory
        options.add_argument('--disable-gpu')  # GPU not needed for scraping
        options.add_argument('--disable-dev-shm-usage')  # Overcome limited resource problems
        options.add_argument('--no-sandbox')  # Required for Docker
        
        # Anti-detection measures
        # Why: Appear as real user, not bot
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument('--disable-automation')
        options.add_argument('--disable-infobars')
        
        # Random window size
        # Why: Bots often use same window size (1920x1080)
        # Randomize to appear more human
        widths = [1366, 1920, 1440, 1536]
        heights = [768, 1080, 900, 864]
        width = random.choice(widths)
        height = random.choice(heights)
        options.add_argument(f'--window-size={width},{height}')
        
        # User-Agent rotation
        # Technology: Random selection from predefined list
        # Why: Different browsers, avoid fingerprinting
        user_agent = random.choice(settings.USER_AGENTS)
        options.add_argument(f'user-agent={user_agent}')
        
        # Enable images and JavaScript
        # Why: Some sites check if images load
        # Note: Slower but more realistic
        # Disable for pure text scraping: options.add_argument('--blink-settings=imagesEnabled=false')
        
        try:
            # Initialize driver
            # Technology: undetected_chromedriver
            # Why: Automatically downloads correct ChromeDriver version
            # Alternative: webdriver-manager (another auto-downloader)
            self.driver = uc.Chrome(
                options=options,
                version_main=None  # Auto-detect Chrome version
            )
            
            # Set page load timeout
            # Why: Don't wait forever for slow pages
            # Technology: Selenium timeouts
            self.driver.set_page_load_timeout(settings.SELENIUM_PAGE_TIMEOUT)
            
            # Implicit wait (fallback)
            # Why: Wait for elements before throwing NoSuchElementException
            # Note: Explicit waits (WebDriverWait) are better
            self.driver.implicitly_wait(10)
            
            # Create WebDriverWait instance
            # Technology: Selenium WebDriverWait
            # Why: Wait for specific conditions (better than time.sleep)
            self.wait = WebDriverWait(self.driver, 20)
            
            logger.info("Chrome driver initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Chrome driver: {e}", exc_info=True)
            raise
    
    def random_delay(self, min_delay: int = None, max_delay: int = None):
        """
        Add random delay to appear human.
        
        Technology: time.sleep() with random interval
        Why random delays:
        - Bots make requests at regular intervals
        - Humans have variable response times
        - Avoid triggering rate limits
        
        Pattern: 2-5 seconds is realistic for browsing
        
        Args:
            min_delay: Minimum delay in seconds (default: from settings)
            max_delay: Maximum delay in seconds (default: from settings)
        """
        min_delay = min_delay or settings.REQUEST_DELAY_MIN
        max_delay = max_delay or settings.REQUEST_DELAY_MAX
        
        delay = random.uniform(min_delay, max_delay)
        logger.debug(f"Waiting {delay:.2f} seconds...")
        time.sleep(delay)
    
    def wait_for_element(
        self, 
        by: By, 
        value: str, 
        timeout: int = 20
    ):
        """
        Wait for element to be present in DOM.
        
        Technology: Selenium WebDriverWait with Expected Conditions
        Why better than time.sleep():
        - Only waits as long as needed (faster)
        - Polls every 500ms (default)
        - Throws TimeoutException if element never appears
        
        Common locator strategies (By):
        - By.ID: Fast, unique (best)
        - By.CLASS_NAME: Common, can match multiple
        - By.CSS_SELECTOR: Flexible, powerful
        - By.XPATH: Most powerful, slowest
        
        Args:
            by: Locator strategy (By.ID, By.CLASS_NAME, etc.)
            value: Locator value
            timeout: Maximum wait time in seconds
            
        Returns:
            WebElement if found
            
        Raises:
            TimeoutException if element not found
        """
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((by, value))
            )
            return element
        except TimeoutException:
            logger.error(f"Element not found: {by}='{value}' after {timeout}s")
            raise
    
    def safe_find_element(
        self, 
        by: By, 
        value: str, 
        default: Any = None
    ):
        """
        Find element without throwing exception.
        
        Technology: try-except wrapper around Selenium find_element
        Why: Not all elements exist on every page
        
        Use case: Optional data (rating might not exist for new products)
        
        Args:
            by: Locator strategy
            value: Locator value
            default: Return value if element not found
            
        Returns:
            WebElement if found, default otherwise
        """
        try:
            return self.driver.find_element(by, value)
        except NoSuchElementException:
            logger.debug(f"Element not found: {by}='{value}', returning default")
            return default
    
    def get_page_source(self) -> BeautifulSoup:
        """
        Get parsed page source.
        
        Technology: BeautifulSoup with lxml parser
        Why BeautifulSoup after Selenium:
        - Selenium loads the page (handles JavaScript)
        - BeautifulSoup parses HTML (easier API than Selenium)
        
        Parser choice:
        - lxml: Fastest, most features (recommended)
        - html.parser: Built-in, slower
        - html5lib: Most forgiving, slowest
        
        Returns:
            BeautifulSoup object
        """
        # Get page source from Selenium
        # Note: This is the fully-rendered HTML (after JavaScript)
        page_source = self.driver.page_source
        
        # Parse with BeautifulSoup
        # Technology: lxml parser
        # Why: 5-10x faster than html.parser, handles malformed HTML
        soup = BeautifulSoup(page_source, 'lxml')
        
        return soup
    
    def take_screenshot(self, filename: str = None):
        """
        Take screenshot for debugging.
        
        Technology: Selenium screenshot
        Why: Visual debugging when scraper fails
        
        Use cases:
        - Element not found (see what page actually looks like)
        - Bot detection (see CAPTCHA or block page)
        - Layout changes (site redesign)
        
        Args:
            filename: Screenshot filename (auto-generated if None)
        """
        if filename is None:
            # Generate unique filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshots/screenshot_{timestamp}.png"
        
        try:
            self.driver.save_screenshot(filename)
            logger.info(f"Screenshot saved: {filename}")
        except Exception as e:
            logger.error(f"Failed to save screenshot: {e}")
    
    def scroll_to_element(self, element):
        """
        Scroll element into view.
        
        Technology: JavaScript execution via Selenium
        Why: Some elements only load when visible (lazy loading)
        
        Use case: Infinite scroll pages, lazy-loaded images
        
        Args:
            element: WebElement to scroll to
        """
        try:
            self.driver.execute_script(
                "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                element
            )
            time.sleep(0.5)  # Let scroll animation finish
        except Exception as e:
            logger.error(f"Failed to scroll to element: {e}")
    
    def close(self):
        """
        Close browser and cleanup.
        
        Technology: Selenium quit()
        Why: Release system resources (memory, CPU)
        
        Important: Always call this or use context manager
        Memory leak: Forgetting to close driver
        """
        if self.driver:
            try:
                self.driver.quit()
                logger.info("Browser closed successfully")
            except Exception as e:
                logger.error(f"Error closing browser: {e}")
    
    def __enter__(self):
        """
        Context manager entry.
        
        Technology: Python context manager protocol
        Why: Automatic cleanup with 'with' statement
        
        Usage:
            with FlipkartScraper() as scraper:
                data = scraper.scrape_product(url)
            # Driver automatically closed
        """
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        Context manager exit.
        
        Technology: Python context manager protocol
        Why: Ensure browser closes even if exception occurs
        """
        self.close()
    
    # ========================================================================
    # ABSTRACT METHODS (must be implemented by subclasses)
    # ========================================================================
    
    @abstractmethod
    def scrape_product(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Scrape individual product page.
        
        This method MUST be implemented by subclasses.
        
        Technology: Abstract method
        Why: Each site has different HTML structure
        
        Args:
            url: Product page URL
            
        Returns:
            Dictionary with product data or None if failed
            Expected keys: name, price, original_price, rating, 
                          review_count, image_url, availability
        """
        pass
    
    @abstractmethod
    def scrape_category(
        self, 
        category_url: str, 
        max_products: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Scrape product listing page.
        
        This method MUST be implemented by subclasses.
        
        Technology: Abstract method
        Why: Each site has different listing layout
        
        Args:
            category_url: Category/listing page URL
            max_products: Maximum products to scrape
            
        Returns:
            List of product dictionaries
        """
        pass


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
Example subclass implementation:

class FlipkartScraper(BaseScraper):
    def scrape_product(self, url: str):
        try:
            # Navigate to page
            self.driver.get(url)
            self.random_delay()
            
            # Wait for title to load
            self.wait_for_element(By.CLASS_NAME, "B_NuCI")
            
            # Get page source and parse
            soup = self.get_page_source()
            
            # Extract data
            product = {
                'name': soup.find('span', class_='B_NuCI').text,
                'price': self._extract_price(soup),
                'url': url
            }
            
            return product
            
        except Exception as e:
            logger.error(f"Failed to scrape {url}: {e}")
            self.take_screenshot()  # Debug
            return None
"""
