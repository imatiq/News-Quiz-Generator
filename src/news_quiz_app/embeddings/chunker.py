def chunk_text(text: str, size: int = 300, overlap: int = 40) -> list[str]:
    """Word-based chunking (about 400 tokens at size=300). Overlap keeps context across edges."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    words = text.split()
    if not words:
        return []
    step = size - overlap
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return chunks
