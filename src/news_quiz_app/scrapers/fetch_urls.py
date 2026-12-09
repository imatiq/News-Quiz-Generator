from datetime import datetime, timedelta, timezone
import requests
from bs4 import BeautifulSoup

TABS = ["pakistan-tab", "business-tab", "world-tab"]
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}

def get_urls(site_url):
    soup = BeautifulSoup(requests.get(site_url, headers=HEADERS, timeout=15).text, "html.parser")
    return list(dict.fromkeys(                       # removes duplicates, keeps order
        h2.find_parent("a")["href"]
        for tab in TABS
        for h2 in soup.select(f"#{tab} h2.title-heading")
    ))