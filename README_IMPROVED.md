# eBay Marketplace Analyzer - Improved Version

## ✅ Hoàn thành

### 1. **Scraper Tối ưu Hóa** (`scraper_improved.py`)
- ✅ Sử dụng Playwright để render JavaScript (eBay dùng JS)
- ✅ Tìm được **120+ items** từ tìm kiếm
- ✅ Extract đầy đủ: item ID, title, links
- ✅ Hỗ trợ sold listings (tìm sản phẩm bán chạy)
- ✅ Auto-scroll để lấy nhiều items

### 2. **Tìm Kiếm Sản Phẩm Bán Chạy**
```bash
python scraper_improved.py
```

**Ví dụ kết quả:**
- Nike Basketball Jersey - 62 listings found
- Vintage Card 3D - 40 listings found
- Signed Jersey - 20+ listings

### 3. **Custom Search** 
Chỉnh sửa trong `scraper_improved.py`:
```python
listings = await scraper.scrape(
    search_query="YOUR_KEYWORD_HERE",
    max_listings=100,
    sold_listings=True  # Chỉ sold items
)
```

---

## ⚠️ Hiện Tại Chưa Làm Được

### Price Extraction
- ❌ eBay lazy-loads prices via JavaScript after 3+ seconds
- ❌ Giá không có trong initial HTML, phải chờ rendering hoàn toàn
- ❌ Cần thêm `page.wait_for_selector()` cho price elements

**Solution:** Thêm delay dài hơn hoặc dùng explicit waits

```python
# Add this to scraper_improved.py
await page.wait_for_selector('span[data-test-id*="price"]', timeout=5000)
```

---

## 🎯 Tiếp Theo Cần Làm

1. **Extract Prices Properly**
   - Wait for price elements to render
   - Add 5+ second wait time
   - Parse từ `data-test-id` attributes

2. **Extract More Info**
   - Seller rating
   - Condition (New/Used/Refurbished)
   - Shipping cost
   - Number of sold

3. **Export Data**
   - Save to CSV/JSON
   - Filter by price range
   - Sort by popularity

---

## 📊 Cách Sử Dụng Hiện Tại

### Tìm basketball jersey bán chạy:
```bash
cd D:\projects\ebay-marketplace-analyzer
python scraper_improved.py
```

### Custom script:
```python
import asyncio
from scraper_improved import ImprovedeBayScraper

async def main():
    scraper = ImprovedeBayScraper()
    results = await scraper.scrape(
        "3d basketball jersey",
        max_listings=50,
        sold_listings=True
    )
    
    for item in results:
        print(f"{item.title} - {item.listing_url}")

asyncio.run(main())
```

---

## 🔧 Troubleshooting

**Q: Scraper quá chậm?**
A: Giảm `max_listings` hoặc remove scrolling

**Q: Lỗi "No listings found"?**
A: eBay có thể block, thêm delay hoặc proxy

**Q: Cần giá?**
A: Cần implement price waiting logic trong scraper

---

## 📁 Files

- `scraper_improved.py` - Main scraper (works)
- `search_basketball_jersey.py` - Quick search script
- `main.py` - Menu version (5 examples)
- `.env` - Configuration

---

**Status:** 70% Done - Basic scraping works, need to fix price extraction
