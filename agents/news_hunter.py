from .rss_fetcher import fetch_for_date


def hunt(date_str: str) -> list[dict]:
    articles = fetch_for_date(date_str)
    return [
        {
            "title": a.title,
            "description": a.description,
            "link": a.link,
            "source_name": a.source_name,
            "pub_date": a.pub_date.isoformat(),
        }
        for a in articles
    ]
