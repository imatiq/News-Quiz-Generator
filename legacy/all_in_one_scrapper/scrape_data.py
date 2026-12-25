import newspaper
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}


def scrape_article(url):
    """Returns the article dict, or None if it could not be read."""
    resp = requests.get(url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
        return None
    article = newspaper.Article(url)
    article.download(input_html=resp.text)   # reuse HTML, no second request
    article.parse()
    if not (article.title and article.publish_date and article.text):
        return None
    return {"title": article.title, "publish_date": article.publish_date,
            "content": article.text, "source_url": url, "image":article.imgs}



if __name__ == "__main__":
    while True:
        article = scrape_article(input("Enter article url: "))
        if article:
            print("TITLE: ",article["title"])
            print("PUBLISH DATE: ",article["publish_date"])
            print(article["image"])
        else:
            continue