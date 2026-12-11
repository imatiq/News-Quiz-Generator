import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
r = client.models.embed_content(model="gemini-embedding-001", contents="test")
print("OK, is reset", len(r.embeddings[0].values))