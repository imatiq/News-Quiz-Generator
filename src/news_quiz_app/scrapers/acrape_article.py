import newspaper
import requests
from pathlib import Path
import json

headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}

def scrape_article(url,ID):
    resp = requests.get(url, headers=headers, timeout=15)
    if resp.status_code == 200:
            article = newspaper.Article(url)
            article.download()   # fetches the HTML
            article.parse()      # extracts the fields
            title=article.title
            publish_date=article.publish_date
            content=article.text
            if title and publish_date and content:
                ID=ID+1
                return ID,{"id":ID ,"title":title, "publish_date":publish_date,"content":content, "source_url":url}
            else:

                return None
    return None