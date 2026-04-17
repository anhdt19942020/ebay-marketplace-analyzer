"""
Improved eBay Marketplace Scraper - Updated for 2026 eBay HTML structure
Handles JavaScript-rendered content using Playwright
"""

import asyncio
import logging
import re
import csv
import json
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus, urlencode
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class SellerInfo(BaseModel):
    username: str = "Unknown"
    rating: float = 0.0
    feedback_count: int = 0
    positive_percentage: float = 0.0


class eBayListing(BaseModel):
    item_id: str
    title: str
    price: float
    currency: str = "USD"
    shipping_cost: float = 0.0
    condition: str = "Unknown"
    seller: SellerInfo
    location: str = ""
    bids: int = 0
    is_buy_now: bool = True
    listing_url: str
    sold_status: Optional[str] = None


class ImprovedeBayScraper:
    """Updated eBay Scraper for current eBay structure"""

    def __init__(self, headless=True, timeout=30000, output_dir="output"):
        self.headless = headless
        self.timeout = timeout
        self.base_url = "https://www.ebay.com"
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _build_search_url(self, search_query: str, sold_listings=False, **filters) -> str:
        """Build eBay search URL"""
        params = {
            '_nkw': search_query,
            '_sop': '12',  # Sort by newly listed
        }

        if sold_listings:
            params['LH_Sold'] = '1'
            params['LH_Complete'] = '1'

        if filters.get('min_price'):
            params['_udlo'] = str(filters['min_price'])
        if filters.get('max_price'):
            params['_udhi'] = str(filters['max_price'])
        if filters.get('condition'):
            condition_map = {'new': 1000, 'used': 3000, 'refurbished': 2000}
            if code := condition_map.get(filters['condition'].lower()):
                params['LH_ItemCondition'] = code

        return f"{self.base_url}/sch/i.html?{urlencode(params)}"

    async def scrape(self, search_query: str, max_listings: int = 50, sold_listings=False, **filters) -> List[eBayListing]:
        """Scrape eBay listings using Playwright"""

        url = self._build_search_url(search_query, sold_listings, **filters)
        logger.info(f"Scraping eBay: {search_query}")
        logger.info(f"URL: {url}")

        listings = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            page = await browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            await page.set_viewport_size({"width": 1280, "height": 800})

            try:
                logger.info("Navigating to eBay...")
                await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout)

                # Wait for price elements to load
                logger.info("Waiting for prices to load...")
                try:
                    await page.wait_for_selector('.s-card__price', timeout=10000)
                    logger.info("Prices loaded!")
                except:
                    logger.warning("Timeout waiting for prices, continuing anyway...")

                # Wait for all prices on viewport
                await page.wait_for_timeout(3000)

                # Scroll to trigger lazy loading
                await page.evaluate("window.scrollBy(0, 300)")
                await page.wait_for_timeout(2000)

                # Scroll back up
                await page.evaluate("window.scrollBy(0, -300)")
                await page.wait_for_timeout(1000)

                # Get page content
                html = await page.content()

                # Parse listings - use s-card elements directly (more reliable)
                soup = BeautifulSoup(html, 'html.parser')
                item_cards = soup.find_all('li', class_='s-card')

                # Try to extract price data directly from page using JS
                try:
                    prices_data = await page.evaluate('''
                        () => {
                            const items = document.querySelectorAll('.s-card');
                            const priceMap = {};
                            items.forEach((card, idx) => {
                                const link = card.querySelector('a[href*="/itm/"]');
                                const priceSpan = card.querySelector('.s-card__price');
                                if (link && priceSpan) {
                                    const href = link.getAttribute('href');
                                    const match = href.match(/\/itm\/(\d+)/);
                                    if (match) {
                                        const itemId = match[1];
                                        const price = priceSpan.textContent.trim();
                                        priceMap[itemId] = price;
                                    }
                                }
                            });
                            return priceMap;
                        }
                    ''')
                    logger.info(f"Extracted prices for {len(prices_data)} items via JS")
                    if prices_data:
                        logger.debug(f"Sample item IDs from JS: {list(prices_data.keys())[:5]}")
                except Exception as e:
                    logger.warning(f"Could not extract prices via JS: {e}")
                    prices_data = {}

                logger.info(f"Found {len(item_cards)} item cards")

                # Parse each item card
                for card in item_cards[:max_listings]:
                    try:
                        listing = self._parse_item_card(card, prices_data)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.error(f"Error parsing item: {e}")
                        continue

                # Scroll and load more if needed
                if len(listings) < max_listings:
                    logger.info(f"Scrolling for more items... (have {len(listings)}, need {max_listings})")
                    for _ in range(3):
                        await page.evaluate("window.scrollBy(0, window.innerHeight)")
                        await page.wait_for_timeout(1000)

                        html = await page.content()
                        soup = BeautifulSoup(html, 'html.parser')
                        item_links = soup.find_all('a', href=re.compile(r'/itm/\d+'))

                        for card in item_cards[len(listings):]:
                            if len(listings) >= max_listings:
                                break
                            try:
                                listing = self._parse_item_card(card, prices_data)
                                if listing:
                                    listings.append(listing)
                            except:
                                pass

                        if len(listings) >= max_listings:
                            break

            finally:
                await browser.close()

        return listings[:max_listings]

    def _parse_item_card(self, card, prices_data=None) -> Optional[eBayListing]:
        """Parse item card element directly (more reliable than links)"""
        if prices_data is None:
            prices_data = {}

        try:
            # Get item link and ID from card
            link = card.find('a', href=re.compile(r'/itm/\d+'))
            if not link:
                return None

            href = link.get('href', '')
            item_match = re.search(r'/itm/(\d+)', href)
            if not item_match:
                return None

            item_id = item_match.group(1)

            # Debug: Check if item_id exists in prices_data
            if item_id not in prices_data:
                logger.debug(f"[ID MISMATCH] Item {item_id} not in prices_data")
                if len(prices_data) > 0:
                    logger.debug(f"[SAMPLE IDs] Available: {list(prices_data.keys())[:3]}")

            # Get title - check link text first, then full card text
            title = link.get_text(strip=True)
            if not title or len(title) < 3:
                # Get title from card text (remove price and other suffixes)
                full_text = card.get_text()
                # Take first part before "Opens in a new window" or similar phrases
                title = re.split(r'Opens in a new|Brand New|Buy It Now|or Best Offer', full_text)[0].strip()

            if not title or len(title) < 3:
                return None

            # Clean title: remove "Sold <date>" patterns anywhere in title
            title = re.sub(r'Sold\s+\w+\s+\d{1,2},?\s*\d{4}', '', title).strip()
            # Remove multiple spaces
            title = re.sub(r'\s+', ' ', title).strip()
            if not title or len(title) < 3:
                return None

            # Get price from prices_data (most reliable)
            price = 0.0
            currency = "USD"

            if item_id in prices_data:
                price_text = prices_data[item_id]
                price_match = re.search(r'\$\s*([\d,.]+)', price_text)
                if price_match:
                    try:
                        price = float(price_match.group(1).replace(',', ''))
                        currency = "USD"
                        logger.debug(f"[PRICE MATCH] Item {item_id}: ${price:.2f} from JS")
                    except:
                        pass

            # Fallback: Extract price directly from HTML card if not found in JS data
            if price == 0.0:
                price_span = card.find('span', class_='s-card__price')
                if price_span:
                    price_text = price_span.get_text(strip=True)

                    # Detect currency
                    if 'VND' in price_text.upper():
                        currency = "VND"
                        price_match = re.search(r'([\d,]+(?:\.\d{2})?)', price_text)
                        if price_match:
                            try:
                                price = float(price_match.group(1).replace(',', ''))
                                logger.debug(f"[HTML FALLBACK] Item {item_id}: {price:,.0f} VND from HTML")
                            except:
                                pass
                    elif 'CNY' in price_text.upper():
                        currency = "CNY"
                        price_match = re.search(r'¥\s*([\d,]+(?:\.\d{2})?)', price_text)
                        if price_match:
                            try:
                                price = float(price_match.group(1).replace(',', ''))
                            except:
                                pass
                    elif '$' in price_text:
                        currency = "USD"
                        price_match = re.search(r'\$\s*([\d,]+(?:\.\d{2})?)', price_text)
                        if price_match:
                            try:
                                extracted_price = float(price_match.group(1).replace(',', ''))
                                if extracted_price < 100000:
                                    price = extracted_price
                                    logger.debug(f"[HTML FALLBACK] Item {item_id}: ${price:.2f} from HTML")
                                else:
                                    logger.debug(f"[PRICE IGNORED] Item {item_id}: Price too high")
                            except:
                                pass

            # Get condition
            condition = "Used"
            card_text_lower = card.get_text().lower()
            if 'new' in card_text_lower:
                condition = "New"
            elif 'refurbished' in card_text_lower:
                condition = "Refurbished"

            # Get shipping info
            shipping_cost = 0.0
            if 'free shipping' in card_text_lower or 'free ship' in card_text_lower:
                shipping_cost = 0.0

            # Extract seller info
            seller_name = "Unknown"
            seller_rating = 0.0
            card_text_lower = card.get_text().lower()

            # Look for seller patterns
            seller_patterns = [
                r'sold\s+by\s+([^(]+)\s*\(([^)]+)\)',
                r'seller:\s*([^(]+)\s*\(([^)]+)\)',
            ]

            for pattern in seller_patterns:
                seller_match = re.search(pattern, card_text_lower)
                if seller_match:
                    seller_name = seller_match.group(1).strip()
                    rating_text = seller_match.group(2)
                    # Extract percentage or number
                    rating_match = re.search(r'([\d.]+)', rating_text)
                    if rating_match:
                        try:
                            seller_rating = float(rating_match.group(1))
                        except:
                            pass
                    break

            # Create and return listing
            listing = eBayListing(
                item_id=item_id,
                title=title[:100],
                price=price,
                currency=currency,
                shipping_cost=shipping_cost,
                condition=condition,
                seller=SellerInfo(username=seller_name, rating=seller_rating),
                listing_url=href
            )

            return listing

        except Exception as e:
            logger.error(f"Error parsing card: {e}")
            return None

    def _parse_item_link(self, link, soup, prices_data=None) -> Optional[eBayListing]:
        """Parse individual item link and extract data"""
        if prices_data is None:
            prices_data = {}

        try:
            href = link.get('href', '')
            if not href:
                return None

            # Extract item ID from URL
            item_match = re.search(r'/itm/(\d+)', href)
            if not item_match:
                return None

            item_id = item_match.group(1)

            # Get title from link or surrounding text
            title = link.get_text(strip=True)

            # If no title in link text, try to find in parent
            if not title:
                parent_container = link.find_parent(['li', 'div'])
                if parent_container:
                    # Look for title spans
                    title_elem = parent_container.find(['h3', 'span'], class_=re.compile('title|name|SECONDARY', re.I))
                    if title_elem:
                        title = title_elem.get_text(strip=True)

            # Skip if no valid title
            if not title or len(title) < 3 or 'shop on ebay' in title.lower():
                return None

            # Find the s-card container (main item container)
            parent = link.find_parent('li', class_='s-card')
            if not parent:
                # Fallback: look for s-card-container
                parent = link.find_parent(['div', 'li'])
                if parent and 's-card' not in ' '.join(parent.get('class', [])):
                    # Keep going up
                    for _ in range(5):
                        parent = parent.parent
                        if not parent:
                            break
                        if 's-card' in ' '.join(parent.get('class', [])):
                            break

            if not parent:
                return None

            # Extract price
            price = 0.0

            # Method 1: Use data from JavaScript extraction (most reliable for current eBay)
            if item_id in prices_data:
                price_text = prices_data[item_id]
                price_match = re.search(r'\$\s*([\d,.]+)', price_text)
                if price_match:
                    try:
                        price = float(price_match.group(1).replace(',', ''))
                    except:
                        pass

            # Method 2: Find s-card__price span (fallback)
            if price == 0.0:
                price_span = parent.find('span', class_='s-card__price')
                if price_span:
                    price_text = price_span.get_text(strip=True)
                    price_match = re.search(r'\$\s*([\d,.]+)', price_text)
                    if price_match:
                        try:
                            price = float(price_match.group(1).replace(',', ''))
                        except:
                            pass

            # Method 3: Fallback - search all text in parent
            if price == 0.0:
                parent_text = parent.get_text()
                price_matches = re.findall(r'\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)', parent_text)
                if price_matches:
                    try:
                        price = float(price_matches[0].replace(',', ''))
                    except:
                        pass

            # Extract condition
            condition = "Used"
            parent_text_lower = parent.get_text().lower()
            if 'new' in parent_text_lower:
                condition = "New"
            elif 'refurbish' in parent_text_lower:
                condition = "Refurbished"
            elif 'used' in parent_text_lower:
                condition = "Used"

            # Extract shipping
            shipping_cost = 0.0
            if 'free shipping' in parent_text_lower or 'free ship' in parent_text_lower:
                shipping_cost = 0.0

            # Look for shipping cost
            shipping_match = re.search(r'shipping[:\s]+\$(\d+\.?\d*)', parent_text_lower)
            if shipping_match:
                try:
                    shipping_cost = float(shipping_match.group(1))
                except:
                    pass

            # Extract seller info
            seller_name = "Unknown"
            seller_rating = 0.0

            # Look for seller name and rating in parent
            seller_match = re.search(r'sold by\s+([^(]+)\s*\(([^)]+)\)?', parent_text_lower)
            if seller_match:
                seller_name = seller_match.group(1).strip()
                rating_text = seller_match.group(2)
                rating_match = re.search(r'([\d.]+)%?', rating_text)
                if rating_match:
                    try:
                        seller_rating = float(rating_match.group(1)) / 100 if '%' in rating_text else float(rating_match.group(1))
                    except:
                        pass

            # Create listing object with extracted info
            listing = eBayListing(
                item_id=item_id,
                title=title[:100],
                price=price,
                shipping_cost=shipping_cost,
                condition=condition,
                seller=SellerInfo(
                    username=seller_name,
                    rating=seller_rating
                ),
                listing_url=href
            )

            return listing

        except Exception as e:
            logger.error(f"Error parsing item: {e}")
            return None

    def export_json(self, listings: List[eBayListing], filename: str = "ebay_results.json") -> str:
        """Export listings to JSON format"""
        try:
            filepath = self.output_dir / filename
            data = []
            for listing in listings:
                data.append({
                    "item_id": listing.item_id,
                    "title": listing.title,
                    "price": listing.price,
                    "currency": listing.currency,
                    "condition": listing.condition,
                    "shipping_cost": listing.shipping_cost,
                    "seller": {
                        "username": listing.seller.username,
                        "rating": listing.seller.rating
                    },
                    "url": listing.listing_url,
                    "scraped_at": datetime.now().isoformat()
                })

            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            logger.info(f"Exported {len(listings)} listings to {filepath}")
            return str(filepath)
        except Exception as e:
            logger.error(f"Error exporting JSON: {e}")
            return ""

    def export_csv(self, listings: List[eBayListing], filename: str = "ebay_results.csv") -> str:
        """Export listings to CSV format"""
        try:
            filepath = self.output_dir / filename
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Item ID", "Title", "Price", "Currency", "Condition",
                    "Shipping Cost", "Seller", "Seller Rating", "URL"
                ])

                for listing in listings:
                    price_str = f"{listing.price:.2f}" if listing.price > 0 else "N/A"
                    currency_symbol = "$" if listing.currency == "USD" else listing.currency
                    writer.writerow([
                        listing.item_id,
                        listing.title,
                        price_str,
                        listing.currency,
                        listing.condition,
                        f"${listing.shipping_cost:.2f}" if listing.shipping_cost > 0 else "FREE",
                        listing.seller.username,
                        f"{listing.seller.rating:.0%}" if listing.seller.rating > 0 else "N/A",
                        listing.listing_url
                    ])

            logger.info(f"Exported {len(listings)} listings to {filepath}")
            return str(filepath)
        except Exception as e:
            logger.error(f"Error exporting CSV: {e}")
            return ""


async def test_scraper():
    """Test the improved scraper"""
    scraper = ImprovedeBayScraper(output_dir="output/ebay")

    listings = await scraper.scrape(
        search_query="3d basketball jersey",
        max_listings=20,
        sold_listings=True
    )

    print(f"\n[SUCCESS] Found {len(listings)} listings\n")

    if listings:
        print("=" * 150)
        print(f"{'Title':<50} {'Price':<15} {'Curr':<6} {'Condition':<12} {'Shipping':<10} {'Seller':<20}")
        print("=" * 150)

        for listing in listings:
            title = listing.title[:47]
            price = f"{listing.price:,.0f}" if listing.price > 0 else "N/A"
            currency = listing.currency
            condition = listing.condition[:10]
            shipping = f"${listing.shipping_cost:.2f}" if listing.shipping_cost > 0 else "FREE"
            seller = listing.seller.username[:17] if listing.seller.username else "Unknown"

            print(f"{title:<50} {price:>14} {currency:<6} {condition:<12} {shipping:<10} {seller:<20}")

        print("=" * 130)

        # Print top deals
        print(f"\n[TOP DEALS] Cheapest items:")
        sorted_listings = sorted(listings, key=lambda x: x.price if x.price > 0 else float('inf'))
        for listing in sorted_listings[:5]:
            if listing.price > 0:
                print(f"  ${listing.price:.2f} - {listing.title[:60]}")

        print(f"\n[STATS]")
        prices_with_values = [l.price for l in listings if l.price > 0]
        if prices_with_values:
            avg_price = sum(prices_with_values) / len(prices_with_values)
            print(f"  Avg price: ${avg_price:.2f}")
            print(f"  Price range: ${min(prices_with_values):.2f} - ${max(prices_with_values):.2f}")
            print(f"  Items with prices: {len(prices_with_values)}/{len(listings)}")
        else:
            print(f"  No items with prices found")

        # Export data
        print(f"\n[EXPORTING]")
        csv_path = scraper.export_csv(listings)
        json_path = scraper.export_json(listings)
        print(f"  CSV: {csv_path}")
        print(f"  JSON: {json_path}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_scraper())
