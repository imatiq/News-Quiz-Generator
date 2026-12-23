import logging

import requests
from bs4 import BeautifulSoup

SECTIONS = ["pakistan", "business", "world"]
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}

log = logging.getLogger("scraper")


def fetch(url):
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.text


def get_urls(site_url):
    html = fetch(site_url)
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for s in SECTIONS:
        found = soup.select(
            f'.sport-section1:has(li.showhide_{s}) .today-paper-col-left a[href*="/story/"], '
            f'li.showhide_{s} a[href*="/story/"]'
        )
        log.info("%s: %d anchors", s, len(found))
        links += [a["href"] for a in found]
    if not links:
        log.warning("HTML length: %d | showhide_ present: %s", len(html), "showhide_" in html)
    return list(dict.fromkeys(links))