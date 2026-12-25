"""All tunable settings in one place (override any of them from .env)."""
import os

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

# ---- retrieval / rerank ----
RETRIEVE_K = int(os.getenv("QA_RETRIEVE_K", "20"))      # chunks fetched from Chroma
TOP_N = int(os.getenv("QA_TOP_N", "5"))                  # chunks kept after rerank
USE_CROSS_ENCODER = os.getenv("QA_USE_CROSS_ENCODER", "1") == "1"
RERANKER_MODEL = os.getenv("QA_RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

# ---- relevance check (tune these using QA_DEBUG=1 output) ----
MIN_RERANK_SCORE = float(os.getenv("QA_MIN_RERANK_SCORE", "-4.0"))  # cross-encoder logit
MAX_DISTANCE = float(os.getenv("QA_MAX_DISTANCE", "0.55"))          # cosine distance (fallback)

# ---- LLMs ----
GEMINI_MODELS = [
    m.strip()
    for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
    if m.strip()
]
OLLAMA_MODEL = os.getenv("OLLAMA_QA_MODEL", "llama3")

DEBUG = os.getenv("QA_DEBUG", "0") == "1"
NO_INFO_MESSAGE = "sorry! I don't have information about this.."
