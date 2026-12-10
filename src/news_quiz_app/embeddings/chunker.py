import math


def estimate_tokens(text: str) -> int:
    """Rough token count (no tokenizer needed): the larger of words*1.35 and chars/4."""
    return max(math.ceil(len(text.split()) * 1.35), math.ceil(len(text) / 4))


def chunk_text(text: str, max_tokens: int = 2000, chunk_tokens: int = 1500, overlap_tokens: int = 150) -> list[str]:
    """One chunk if the text fits in max_tokens; otherwise word-based chunks of ~chunk_tokens with overlap."""
    if overlap_tokens >= chunk_tokens:
        raise ValueError("overlap_tokens must be smaller than chunk_tokens")
    words = text.split()
    if not words:
        return []
    total = estimate_tokens(text)
    if total <= max_tokens:
        return [" ".join(words)]

    tokens_per_word = total / len(words)  # this text's own ratio (Urdu/mixed text costs more)
    size = max(1, int(chunk_tokens / tokens_per_word))
    step = max(1, size - int(overlap_tokens / tokens_per_word))
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return chunks