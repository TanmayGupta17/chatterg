"""Fetch the current version of every source and confirm each passage's evidence still appears in it.

Run this before publishing new source data:  python scripts/verify_sources.py
"""
import io
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatterg.db import latest_sources, load_seed  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (compatible; source-check)"}


def normalise(text: str) -> str:
    text = text.replace("/uni20B9.INDIAN_RUPEE_SIGN", "₹").replace("`", "₹")
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[“”\"]", '"', text).replace("’", "'")
    return re.sub(r"\s+", "", text)  # PDFs break words and lines unpredictably


def fetch_text(url: str) -> str:
    response = requests.get(url, headers=UA, timeout=60)
    response.raise_for_status()
    if response.content[:5] == b"%PDF-":
        reader = PdfReader(io.BytesIO(response.content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    soup = BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text(" ")


def check(source: dict) -> list[str]:
    try:
        page = normalise(fetch_text(source["url"]))
    except Exception as error:  # report every source, not just the first failure
        return [f"{source['title']}: could not fetch ({error})"]
    return [
        f"{source['title']} / {passage['key']}: not found: {evidence!r}"
        for passage in source["passages"]
        for evidence in passage["evidence"]
        if normalise(evidence) not in page
    ]


def main() -> int:
    sources = latest_sources(load_seed()["sources"])
    with ThreadPoolExecutor(8) as pool:
        problems = [p for result in pool.map(check, sources) for p in result]
    print("\n".join(problems) or f"All evidence found in {len(sources)} sources.")
    return bool(problems)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.exit(main())
