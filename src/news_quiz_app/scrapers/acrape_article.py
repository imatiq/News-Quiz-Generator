import newspaper
import requests

headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}


def scrape_article(url):
    """Returns the article dict, or None if it could not be read. The database assigns the id."""
    resp = requests.get(url, headers=headers, timeout=15)
    if resp.status_code != 200:
        return None
    article = newspaper.Article(url)
    article.download()   # fetches the HTML
    article.parse()      # extracts the fields
    if not (article.title and article.publish_date and article.text):
        return None
    return {"title": article.title, "publish_date": article.publish_date,
            "content": article.text, "source_url": url}
