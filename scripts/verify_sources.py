"""Fetch the current version of every source and confirm each passage's evidence still appears in it.

Run this before publishing new source data:  python scripts/verify_sources.py
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatterg.db import latest_sources, load_seed  # noqa: E402
from documents import fetch, fix_glyphs, html_text, pdf_pages  # noqa: E402


def normalise(text: str) -> str:
    text = re.sub(r"[“”]", '"', fix_glyphs(text).lower()).replace("’", "'")
    return re.sub(r"\s+", "", text)  # PDFs break words and lines unpredictably


def fetch_text(url: str) -> str:
    content, is_pdf = fetch(url)
    return "\n".join(pdf_pages(content)) if is_pdf else html_text(content)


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
