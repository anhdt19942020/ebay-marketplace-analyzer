"""Search for wearable 3D basketball jerseys only (no cards/patches)"""
import asyncio
import logging
from scraper_improved import ImprovedeBayScraper, eBayListing
from typing import List

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def filter_wearable_jerseys(listings: List[eBayListing]) -> List[eBayListing]:
    """Filter to keep only wearable jerseys, exclude cards/patches/etc"""

    # Words that indicate it's NOT a wearable jersey
    exclude_keywords = [
        'card', 'patch', 'swatch', 'game used', 'upper deck', 'panini', 'donruss',
        'poster', 'keychain', 'cap', 'hat', 'snapback', 'pin', 'figurine',
        'autographed card', 'trading card', 'rc', 'rookie card',
        'holographic', 'lenticular'
    ]

    filtered = []
    for listing in listings:
        title_lower = listing.title.lower()

        # Check if title contains any exclude keywords
        is_excluded = any(keyword in title_lower for keyword in exclude_keywords)

        # Must contain "jersey" or "shirt" or "apparel"
        is_wearable = any(word in title_lower for word in ['jersey', 'shirt', 'apparel', 'uniform'])

        # Keep if it's wearable AND not excluded
        if is_wearable and not is_excluded:
            filtered.append(listing)
            logger.info(f"[KEEP] {listing.title[:60]}")
        elif is_wearable:
            logger.info(f"[SKIP] {listing.title[:60]} (contains: {[k for k in exclude_keywords if k in title_lower][0]})")

    return filtered


async def main():
    print("\n" + "="*80)
    print("SEARCH: 3D Basketball Jerseys (Wearable Only)")
    print("="*80 + "\n")

    scraper = ImprovedeBayScraper(output_dir="output/ebay_wearable")

    # Search for 3D basketball jerseys
    listings = await scraper.scrape(
        search_query="3d basketball jersey",
        max_listings=50,
        sold_listings=True
    )

    print(f"\n[TOTAL] Found {len(listings)} items\n")

    # Filter to get only wearable jerseys
    print("[FILTERING] Removing cards, patches, posters...\n")
    wearable = filter_wearable_jerseys(listings)

    print(f"\n[RESULT] {len(wearable)} wearable jerseys found!\n")

    if wearable:
        print("="*140)
        print(f"{'Title':<60} {'Price':>12} {'Curr':<6} {'Seller':<20}")
        print("="*140)

        for item in wearable:
            title = item.title[:57]
            price = f"{item.price:,.0f}" if item.price > 0 else "N/A"
            currency = item.currency
            seller = item.seller.username[:17] if item.seller.username else "Unknown"

            print(f"{title:<60} {price:>12} {currency:<6} {seller:<20}")

        print("="*140)

        # Export filtered data
        print(f"\n[EXPORTING]")
        csv_path = scraper.export_csv(wearable, "wearable_jerseys.csv")
        json_path = scraper.export_json(wearable, "wearable_jerseys.json")
        print(f"  CSV: {csv_path}")
        print(f"  JSON: {json_path}")

        # Stats
        print(f"\n[STATS]")
        print(f"  Total items scraped: {len(listings)}")
        print(f"  Wearable jerseys: {len(wearable)}")
        print(f"  Filtered out: {len(listings) - len(wearable)}")

        prices = [l.price for l in wearable if l.price > 0]
        if prices:
            print(f"  Avg price: {sum(prices)/len(prices):,.0f} {wearable[0].currency}")
            print(f"  Price range: {min(prices):,.0f} - {max(prices):,.0f} {wearable[0].currency}")
    else:
        print("[WARNING] No wearable jerseys found!")


if __name__ == "__main__":
    asyncio.run(main())
