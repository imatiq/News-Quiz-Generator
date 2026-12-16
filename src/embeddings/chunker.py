import math


def estimate_tokens(text: str) -> int:
    """Rough token count (no tokenizer needed): the larger of words*1.35 and chars/4."""
    return max(math.ceil(len(text.split()) * 1.35), math.ceil(len(text) / 4))


def chunk_text(text, chunk_tokens=450, overlap_tokens=80):
    """Chunk every article; don't let small articles bypass chunking."""
    words = text.split()
    if not words:
        return []
    total = estimate_tokens(text)
    tokens_per_word = total / len(words)
    size = max(1, int(chunk_tokens / tokens_per_word))
    step = max(1, size - int(overlap_tokens / tokens_per_word))
    chunks = []
    for start in range(0, len(words), step):
        chunk = " ".join(words[start:start + size])
        chunks.append(chunk)
        if start + size >= len(words):
            break
    return chunks