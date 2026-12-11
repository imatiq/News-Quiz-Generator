"""Step 6 - Context: group chunks by article, order them, add Title / Date / URL."""
from __future__ import annotations


def build_context(hits: list[dict]) -> tuple[str, list[dict]]:
    """Returns (context_string, sources). Articles keep the rank of their best chunk."""
    order: list[str] = []
    groups: dict[str, list[dict]] = {}
    for h in hits:  # hits are already best-first
        url = h["source"]
        if url not in groups:
            groups[url] = []
            order.append(url)
        groups[url].append(h)

    blocks, sources = [], []
    for url in order:
        chunks = sorted(groups[url], key=lambda h: h.get("chunk", 0))
        seen, texts = set(), []
        for c in chunks:  # drop exact duplicate chunks
            if c["text"] not in seen:
                seen.add(c["text"])
                texts.append(c["text"])
        first = chunks[0]
        blocks.append(
            f"Title: {first.get('title', '')}\nDate: {first.get('date', 'date not available')}\n"
            f"URL: {url}\nText: " + "\n".join(texts)
        )
        sources.append({"url": url, "date": first.get("date"), "title": first.get("title")})
    return "\n\n---\n\n".join(blocks), sources
