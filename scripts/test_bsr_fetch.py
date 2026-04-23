"""Save full Amazon product page to disk for analysis."""
import re
import requests

asin = "B0GVZ5BPKQ"
url = f"https://www.amazon.com/dp/{asin}"
headers = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
}

resp = requests.get(url, headers=headers, timeout=15)
txt = resp.text
print(f"Status: {resp.status_code}  Length: {len(txt)}")

with open("/tmp/amazon_page.html", "w", encoding="utf-8") as f:
    f.write(txt)
print("Saved to /tmp/amazon_page.html")

# Quick BSR patterns
for needle in ["productDetails", "detailBullets", "Best Sellers Rank",
               "Amazon Best Sellers Rank", "#1,", "#2,", "Sales Rank"]:
    idx = txt.find(needle)
    if idx >= 0:
        print(f"\nHIT: '{needle}' @ {idx}:")
        print(txt[max(0,idx-20):idx+200])







