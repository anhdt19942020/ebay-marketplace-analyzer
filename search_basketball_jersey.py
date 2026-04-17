"""Search for 3D Basketball Jerseys on eBay"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from scraper import eBayScraper
from config import load_config

async def search_jerseys():
    # Cấu hình tìm kiếm
    search_params = {
        "search_query": "3d basketball jersey",
        "sold_listings": True,      # Chỉ xem sản phẩm đã bán
        "max_listings": 100,        # Lấy tối đa 100 sản phẩm
    }

    config = load_config()
    scraper = eBayScraper(
        proxy_config=config['proxy'],
        rate_limit=config['rate_limit'],
        cache_config=config['cache'],
        output_dir=config['output_dir']
    )

    print("\n[SEARCH] 3D Basketball Jersey (sold listings)")
    print(f"[INFO] Max results: 100\n")

    results = await scraper.run(search_params, export_formats=['json', 'csv'])

    if results:
        print(f"\n[SUCCESS] Found {len(results)} listings\n")
        print("=" * 80)
        print(f"{'Title':<50} {'Price':<10} {'Condition':<12} {'Seller':<15}")
        print("=" * 80)

        for listing in results[:20]:  # Show top 20
            title = listing['title'][:48]
            price = f"${listing['price']:.2f}" if listing['price'] else "N/A"
            condition = listing['condition'][:10]
            seller = listing['seller']['username'][:13]

            print(f"{title:<50} {price:<10} {condition:<12} {seller:<15}")

        print("=" * 80)
        print(f"\n[SAVED] Full data saved to: output/ebay/")
        print(f"   - ebay_results.json")
        print(f"   - ebay_results.csv")
    else:
        print("[ERROR] No listings found")

if __name__ == "__main__":
    asyncio.run(search_jerseys())
