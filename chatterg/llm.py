"""Optional: let a hosted LLM phrase the answer. Off unless LLM_API_KEY is set.

Works with any OpenAI-compatible endpoint. The reply is used only if it passes
the checks below. Otherwise the source passage itself is shown.
"""
import logging
import os
import re

import httpx

PROMPT = (
    "You explain mutual fund facts to a beginner. Answer the question using only the source passage. "
    "Use plain language and at most three sentences. Keep every condition and number exactly as given. "
    "Do not give advice, opinions or links. If the passage does not answer the question, reply NONE."
)
log = logging.getLogger(__name__)


def numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in re.findall(r"\d[\d,.]*", text)}


def is_grounded(reply: str, passage: str) -> bool:
    from .answer import sentence_count
    from .rules import is_advice

    return (
        bool(reply)
        and reply != "NONE"
        and len(reply) <= 700
        and sentence_count(reply) <= 3
        and numbers(reply) == numbers(passage)
        and "http" not in reply
        and not is_advice(reply)
    )


class LLMWriter:
    def __init__(self, base_url: str, api_key: str, model: str, client: httpx.Client | None = None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.client = client or httpx.Client(timeout=12)
        self.headers = {"Authorization": f"Bearer {api_key}"}

    @classmethod
    def from_env(cls) -> "LLMWriter | None":
        settings = [os.environ.get(k, "").strip() for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")]
        return cls(*settings) if all(settings) else None

    def rewrite(self, question: str, passage: str) -> str | None:
        try:
            response = self.client.post(
                self.url,
                headers=self.headers,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": PROMPT},
                        {"role": "user", "content": f"Source passage:\n{passage}\n\nQuestion:\n{question}"},
                    ],
                },
            )
            response.raise_for_status()
            reply = response.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError) as error:
            log.warning("LLM unavailable, using source text: %s", type(error).__name__)
            return None
        return reply if is_grounded(reply, passage) else None
