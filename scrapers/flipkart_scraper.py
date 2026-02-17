"""
scrapers/flipkart_scraper.py

Flipkart-specific scraper implementation.

Technology: Selenium + BeautifulSoup
Why Flipkart needs Selenium:
- Heavy JavaScript usage (React/Angular)
- Dynamic content loading
- Anti-bot protection (Cloudflare)

Site Structure:
- Product pages: /product-name/p/itm...
- Listing pages: /search?q=... or /category-name/...

Challenges:
- Frequent HTML structure changes
- A/B testing (different layouts for different users)
- Rate limiting
- CAPTCHA on suspicious traffic
"""

import re
import logging
from typing import Dict, List, Optional, Any
from decimal import Decimal

from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from scrapers.base_scraper import BaseScraper

# ============================================================================
# LOGGING
# ============================================================================

logger = logging.getLogger(__name__)


# ============================================================================
# FLIPKART SCRAPER
# ============================================================================

class FlipkartScraper(BaseScraper):
    """
    Scraper for Flipkart.com
    
    Technology: Inherits from BaseScraper
    Why: Reuse driver setup, delays, error handling
    
    Flipkart-specific:
    - CSS selectors for product data
    - Price format parsing (₹1,23,456)
    - Rating extraction (4.3 ★)
    - Pagination handling
    """
    
    def __init__(self, headless: bool = None):
        """Initialize Flipkart scraper."""
        super().__init__(headless)
        self.base_url = "https://www.flipkart.com"
        logger.info("FlipkartScraper initialized")
    
    def scrape_product(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Scrape individual Flipkart product page.
        
        Technology: Selenium for loading + BeautifulSoup for parsing
        Why both:
        - Selenium: Load JavaScript content
        - BeautifulSoup: Easier HTML navigation
        
        Data extracted:
        - Product name
        - Current price
        - Original price (MRP)
        - Discount percentage
        - Rating (1-5 scale)
        - Number of reviews
        - Image URL
        - Availability
        
        CSS Selectors (as of 2024 - may change):
        - Title: .B_NuCI or .VU-ZEz
        - Price: ._30jeq3 or ._1_WHN1
        - Rating: ._3LWZlK
        - Reviews: ._2_R_DZ
        
        Args:
            url: Full Flipkart product URL
            
        Returns:
            Product data dictionary or None if failed
        """
        try:
            logger.info(f"Scraping product: {url}")
            
            # Navigate to product page
            # Technology: Selenium WebDriver
            self.driver.get(url)
            
            # Random delay to appear human
            # Why: Avoid triggering anti-bot systems
            self.random_delay()
            
            # Wait for key element to load
            # Technology: Explicit wait (better than time.sleep)
            # Why: Page loads asynchronously, need to wait for content
            try:
                self.wait_for_element(By.CSS_SELECTOR, "span.B_NuCI, span.VU-ZEz", timeout=15)
            except TimeoutException:
                logger.warning("Product title not found, trying alternative selectors...")
                # Flipkart sometimes changes selectors
                # Take screenshot for debugging
                self.take_screenshot(f"screenshots/failed_product_{int(time.time())}.png")
            
            # Get parsed HTML
            # Technology: BeautifulSoup with lxml parser
            # Why: Easier to navigate than Selenium's API
            soup = self.get_page_source()
            
            # Extract product data
            # Note: Use helper methods for complex extractions
            product_data = {
                'name': self._extract_name(soup),
                'url': url,
                'current_price': self._extract_current_price(soup),
                'original_price': self._extract_original_price(soup),
                'rating': self._extract_rating(soup),
                'review_count': self._extract_review_count(soup),
                'image_url': self._extract_image_url(soup),
                'availability': self._check_availability(soup)
            }
            
            # Validate required fields
            # Why: Don't store incomplete data
            if not product_data['name'] or not product_data['current_price']:
                logger.error("Missing required fields (name or price)")
                return None
            
            logger.info(f"Successfully scraped: {product_data['name']}")
            return product_data
            
        except Exception as e:
            logger.error(f"Failed to scrape product {url}: {e}", exc_info=True)
            self.take_screenshot()
            return None
    
    def scrape_category(
        self, 
        category_url: str, 
        max_products: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Scrape product listing/category page.
        
        Technology: Selenium for infinite scroll + BeautifulSoup for parsing
        
        Flipkart listing page features:
        - Infinite scroll (JavaScript loads more products)
        - Filters (price, brand, rating)
        - Sorting options
        - Pagination (sometimes)
        
        Strategy:
        1. Load page
        2. Scroll down to load more products
        3. Extract product cards
        4. Get product URLs
        5. Optionally scrape each product page
        
        Args:
            category_url: Flipkart category or search URL
            max_products: Maximum number of products to collect
            
        Returns:
            List of product URLs or product data
        """
        try:
            logger.info(f"Scraping category: {category_url}")
            
            # Navigate to listing page
            self.driver.get(category_url)
            self.random_delay()
            
            # Wait for product grid to load
            # Technology: Explicit wait for product cards
            try:
                self.wait_for_element(By.CSS_SELECTOR, "div._1AtVbE, div._13oc-S", timeout=15)
            except TimeoutException:
                logger.error("Product listing not loaded")
                return []
            
            # Scroll to load more products (if infinite scroll)
            # Technology: JavaScript execution via Selenium
            # Why: Trigger lazy loading
            self._scroll_listing_page()
            
            # Get page source
            soup = self.get_page_source()
            
            # Extract product URLs from listing
            # Technology: BeautifulSoup find_all()
            # Why: Find all matching elements
            product_urls = self._extract_product_urls(soup, max_products)
            
            logger.info(f"Found {len(product_urls)} products in category")
            
            # Option 1: Return just URLs (faster)
            # Use case: Store URLs, scrape details later with Celery
            # return product_urls
            
            # Option 2: Scrape each product page (slower but complete)
            # Use case: Need all data immediately
            products = []
            for url in product_urls[:max_products]:
                product_data = self.scrape_product(url)
                if product_data:
                    products.append(product_data)
                
                # Delay between products
                # Why: Avoid rate limiting
                self.random_delay(min_delay=3, max_delay=7)
            
            return products
            
        except Exception as e:
            logger.error(f"Failed to scrape category {category_url}: {e}", exc_info=True)
            return []
    
    # ========================================================================
    # HELPER METHODS (private)
    # ========================================================================
    
    def _extract_name(self, soup) -> Optional[str]:
        """
        Extract product name from page.
        
        Technology: BeautifulSoup find() with multiple selectors
        Why multiple selectors: Flipkart A/B tests different layouts
        
        Selector priority (try in order):
        1. span.B_NuCI - Most common
        2. span.VU-ZEz - Alternative layout
        3. h1.yhB1nd - Older layout
        """
        # Try multiple selectors
        # Technology: Short-circuit evaluation
        # Why: Stop at first match (efficient)
        name_elem = (
            soup.find('span', class_='B_NuCI') or
            soup.find('span', class_='VU-ZEz') or
            soup.find('h1', class_='yhB1nd')
        )
        
        if name_elem:
            # Clean text
            # Technology: String strip()
            # Why: Remove leading/trailing whitespace
            name = name_elem.text.strip()
            return name
        
        logger.warning("Product name not found")
        return None
    
    def _extract_current_price(self, soup) -> Optional[Decimal]:
        """
        Extract current selling price.
        
        Technology: Regular expressions + Decimal
        Why Decimal: Exact precision for money (FLOAT has rounding errors)
        
        Price formats on Flipkart:
        - ₹1,999 (with comma separator)
        - ₹99,999 (5 digits with comma)
        - ₹10 (no comma)
        
        Regex pattern: Extract all digits and decimal point
        """
        # Try multiple selectors
        price_elem = (
            soup.find('div', class_='_30jeq3') or
            soup.find('div', class_='_1_WHN1') or
            soup.find('div', class_='_3qQ9m1')
        )
        
        if price_elem:
            # Extract price text: "₹1,999" -> "1999"
            # Technology: Regular expression
            # Pattern: [^\d.] means "not digit or period"
            # Why: Remove currency symbol, commas
            price_text = price_elem.text
            price_clean = re.sub(r'[^\d.]', '', price_text)
            
            try:
                # Convert to Decimal
                # Technology: Python decimal.Decimal
                # Why: Financial calculations require exact precision
                # Alternative: float (faster but rounding errors)
                return Decimal(price_clean)
            except Exception as e:
                logger.error(f"Failed to parse price '{price_text}': {e}")
        
        return None
    
    def _extract_original_price(self, soup) -> Optional[Decimal]:
        """
        Extract original price (MRP) before discount.
        
        Technology: Same as current price extraction
        Why: Calculate discount percentage
        
        Note: Only present if product is discounted
        """
        # Original price usually strikethrough
        # CSS selector may include text-decoration: line-through
        mrp_elem = (
            soup.find('div', class_='_3I9_wc') or
            soup.find('div', class_='_3auQ3N')
        )
        
        if mrp_elem:
            price_text = mrp_elem.text
            price_clean = re.sub(r'[^\d.]', '', price_text)
            
            try:
                return Decimal(price_clean)
            except:
                pass
        
        return None
    
    def _extract_rating(self, soup) -> Optional[Decimal]:
        """
        Extract product rating (1-5 scale).
        
        Technology: Decimal with 1 decimal place
        Why: Ratings like 4.3, 4.7 (not integers)
        
        Format: "4.3 ★" or just "4.3"
        """
        rating_elem = (
            soup.find('div', class_='_3LWZlK') or
            soup.find('span', class_='_1lRcqv')
        )
        
        if rating_elem:
            # Extract number from "4.3 ★"
            # Technology: Regex to find float
            rating_text = rating_elem.text
            match = re.search(r'(\d+\.?\d*)', rating_text)
            
            if match:
                try:
                    rating = Decimal(match.group(1))
                    # Validate range
                    if 0 <= rating <= 5:
                        return rating
                except:
                    pass
        
        return None
    
    def _extract_review_count(self, soup) -> Optional[int]:
        """
        Extract number of ratings/reviews.
        
        Technology: Regular expression + int conversion
        
        Formats:
        - "1,234 Ratings"
        - "45,678 Ratings & 1,234 Reviews"
        
        Extract first number (rating count)
        """
        review_elem = (
            soup.find('span', class_='_2_R_DZ') or
            soup.find('span', class_='_13vcmD')
        )
        
        if review_elem:
            review_text = review_elem.text
            
            # Extract first number
            # Example: "1,234 Ratings" -> "1234"
            # Technology: Regex \d+
            numbers = re.findall(r'\d+', review_text.replace(',', ''))
            
            if numbers:
                try:
                    return int(numbers[0])
                except:
                    pass
        
        return None
    
    def _extract_image_url(self, soup) -> Optional[str]:
        """
        Extract main product image URL.
        
        Technology: BeautifulSoup find() on img tag
        
        Image locations:
        - Primary image in gallery
        - Thumbnail images
        
        Note: Flipkart uses lazy loading, so we need the 'src' or 'data-src'
        """
        # Find main product image
        # Technology: CSS selector with img tag
        img_elem = soup.find('img', class_='_396cs4')
        
        if img_elem:
            # Try both src and data-src (lazy loading)
            # Technology: Dictionary get() with default
            image_url = img_elem.get('src') or img_elem.get('data-src')
            
            if image_url:
                # Ensure full URL (not relative)
                if image_url.startswith('//'):
                    image_url = 'https:' + image_url
                elif image_url.startswith('/'):
                    image_url = self.base_url + image_url
                
                return image_url
        
        return None
    
    def _check_availability(self, soup) -> bool:
        """
        Check if product is in stock.
        
        Technology: Look for out-of-stock indicators
        Why: Don't track unavailable products
        
        Out-of-stock indicators:
        - "Currently unavailable"
        - "Out of stock"
        - "Notify me" button
        
        Returns:
            True if available, False otherwise
        """
        # Look for out-of-stock text
        # Technology: BeautifulSoup find() with string parameter
        out_of_stock_indicators = [
            "currently unavailable",
            "out of stock",
            "sold out",
            "notify me"
        ]
        
        page_text = soup.get_text().lower()
        
        for indicator in out_of_stock_indicators:
            if indicator in page_text:
                logger.info("Product out of stock")
                return False
        
        # If "Add to cart" button present, likely available
        # Technology: Find button with specific text
        add_to_cart = soup.find('button', text=re.compile(r'add to cart', re.I))
        if add_to_cart:
            return True
        
        # Default: assume available
        return True
    
    def _scroll_listing_page(self):
        """
        Scroll down listing page to load more products.
        
        Technology: JavaScript execution via Selenium
        Why: Flipkart uses infinite scroll (lazy loading)
        
        Strategy:
        1. Get initial page height
        2. Scroll to bottom
        3. Wait for new content to load
        4. Repeat until no new content
        
        Note: Limited to prevent infinite scrolling
        """
        max_scrolls = 3  # Limit scrolls (prevent infinite loop)
        
        for i in range(max_scrolls):
            # Get current page height
            # Technology: JavaScript execution
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            
            # Scroll to bottom
            # Technology: window.scrollTo()
            # Why: Trigger lazy loading
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            
            # Wait for content to load
            # Technology: time.sleep()
            # Why: Give page time to load new products
            import time
            time.sleep(2)
            
            # Check if new content loaded
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            
            if new_height == last_height:
                # No new content, stop scrolling
                break
    
    def _extract_product_urls(self, soup, max_products: int) -> List[str]:
        """
        Extract product URLs from listing page.
        
        Technology: BeautifulSoup find_all()
        Why: Get all product links at once
        
        Product card selectors:
        - a._1fQZEK (product link)
        - div._1AtVbE (product card)
        
        Returns:
            List of product URLs
        """
        product_urls = []
        
        # Find all product links
        # Technology: find_all with CSS class
        # Why: All product cards have this class
        product_links = soup.find_all('a', class_='_1fQZEK')
        
        for link in product_links[:max_products]:
            # Get href attribute
            # Technology: dictionary access on tag
            href = link.get('href')
            
            if href:
                # Convert relative URL to absolute
                if href.startswith('/'):
                    url = self.base_url + href
                else:
                    url = href
                
                product_urls.append(url)
        
        return product_urls


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

"""
Example usage:

# 1. Scrape single product
with FlipkartScraper() as scraper:
    product = scraper.scrape_product(
        "https://www.flipkart.com/apple-iphone-15/p/..."
    )
    print(product)

# 2. Scrape category
with FlipkartScraper(headless=True) as scraper:
    products = scraper.scrape_category(
        "https://www.flipkart.com/search?q=laptops",
        max_products=20
    )
    for product in products:
        print(product['name'], product['current_price'])
"""
