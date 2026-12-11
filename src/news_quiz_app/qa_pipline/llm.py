"""Step 8 - LLMs: Gemini (news answers, with retry + model fallback) and Ollama (local chat)."""
from __future__ import annotations

import os
import random
import time

from news_quiz_app.qa_pipline import qa_config
from news_quiz_app.qa_pipline.prompts import LOCAL_PROMPT


class LLMUnavailable(Exception):
    pass


class GeminiLLM:
    def __init__(self, client=None, models: list[str] | None = None, max_retries: int = 4) -> None:
        if client is None:
            from google import genai

            client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.client = client
        self.models = models or qa_config.GEMINI_MODELS
        self.max_retries = max_retries

    def generate(self, prompt: str) -> str:
        from google.genai import errors

        last_err = None
        for model in self.models:
            for attempt in range(self.max_retries):
                try:
                    resp = self.client.models.generate_content(
                        model=model, contents=prompt, config={"temperature": 0}
                    )
                    if resp.text:
                        return resp.text.strip()
                    last_err = ValueError("empty response")
                except errors.ServerError as e:  # 503 etc: wait and retry
                    last_err = e
                    if attempt < self.max_retries - 1:
                        time.sleep(2 * (2 ** attempt) + random.uniform(0, 1))
                except errors.ClientError as e:
                    last_err = e
                    code = getattr(e, "code", None)
                    if code in (401, 403):
                        raise
                    if code == 404:        # wrong model name: next model
                        break
                    if code == 429:        # rate limit: short wait, then next model if still limited
                        if attempt < self.max_retries - 1:
                            time.sleep(30)
                            continue
                        break
                    raise LLMUnavailable(f"Gemini rejected the request: {e}") from e
        raise LLMUnavailable(f"No Gemini model available ({self.models}): {last_err}")


class LocalLLM:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or qa_config.OLLAMA_MODEL

    def chat(self, user_text: str) -> str:
        try:
            import ollama

            resp = ollama.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": LOCAL_PROMPT},
                    {"role": "user", "content": user_text},
                ],
                options={"temperature": 0.3, "num_predict": 120},
                keep_alive="30m",
            )
            return resp["message"]["content"].strip()
        except Exception as e:  # ollama not running / model not pulled
            raise LLMUnavailable(f"Local LLM (ollama, model={self.model}) unavailable: {e}") from e
