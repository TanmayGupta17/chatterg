"""Split the full official documents into searchable chunks: data/chunks.json.

    python scripts/chunk_sources.py            chunk sources that have no chunks yet
    python scripts/chunk_sources.py --replace  redo the current version of every source
                                               (saved answers that cite a removed chunk stop opening)
"""
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chatterg.db import CHUNKS_PATH, latest_sources, load_chunks, load_seed  # noqa: E402
from documents import fetch, fix_glyphs, html_text, pdf_pages  # noqa: E402

MAX_WORDS, OVERLAP_WORDS, MIN_WORDS = 150, 30, 15  # the embedding model reads 256 tokens
# Mostly performance tables, which ChatterG never stores. Its key facts are in sources.json.
SKIP_TITLES = {"PPFAS monthly factsheet"}
# Information documents end with branch addresses and blank application forms.
END_OF_CONTENT = re.compile(r"LIST OF INVESTOR SERVICE CENTRES")
PERFORMANCE = re.compile(
    r"\bCAGR\b|\bXIRR\b|since inception|past performance|returns? \(%|benchmark returns?|performance of the scheme"
    r"|\d\s*%\s*(?:p\.?a\.?|returns?)|compounding|portfolio turnover ratio|direct plan\s+regula|preparation of the material contained",
    re.I,
)
HEADING = re.compile(r"^\s*(?:\d{1,2}\)\s*(?P<numbered>[^?\n]{5,150}(?:\n[^?\n]{1,100})?\?)|(?P<plain>[A-Z][^.?\n]{4,80}\?)\s*$)", re.M)


def sections(text: str) -> list[tuple[str, str]]:
    """Split at question headings, such as '15) What is expense ratio?'."""
    marks = list(HEADING.finditer(text))
    if not marks:
        return [("", text)]
    parts = [("", text[: marks[0].start()])]
    for mark, following in zip(marks, [*marks[1:], None]):
        title = " ".join((mark["numbered"] or mark["plain"]).split())
        body = text[mark.end() : following.start() if following else None]
        if mark["plain"]:  # an unnumbered heading only holds until the page ends
            body, _, rest = body.partition("\f")
            parts += [(title, body), ("", rest)]
        else:
            parts.append((title, body))
    return parts


def pack(text: str) -> list[str]:
    """Group whole sentences into chunks, repeating the last few for context."""
    text = " ".join(text.split())
    sentences = []
    for sentence in re.split(r"(?<=[.;:?!])\s+(?=[A-Z0-9•(“\"])|\s+(?=•)", text):
        words = sentence.split()
        sentences += [words[i : i + MAX_WORDS] for i in range(0, len(words), MAX_WORDS)]
    chunks, current = [], []
    for words in sentences:
        if current and sum(map(len, current)) + len(words) > MAX_WORDS:
            chunks.append(current)
            tail, size = [], 0
            for previous in reversed(current):
                size += len(previous)
                if size > OVERLAP_WORDS:
                    break
                tail.insert(0, previous)
            current = tail if size + len(words) <= MAX_WORDS else []
        current.append(words)
    if current:
        chunks.append(current)
    return [" ".join(w for sentence in chunk for w in sentence) for chunk in chunks]


def useful(text: str) -> bool:
    digits = sum(c.isdigit() for c in text) / max(1, len(text))
    return len(text.split()) >= MIN_WORDS and digits < 0.1 and not PERFORMANCE.search(text)


def read(source: dict) -> str:
    content, is_pdf = fetch(source["url"])
    if not is_pdf:
        return html_text(content, main_only=True)
    pages = []
    for page in pdf_pages(content):
        if END_OF_CONTENT.search(page):
            break
        pages.append(page)
    return "\f".join(pages)


def main() -> None:
    done = {} if "--replace" in sys.argv else {(c["title"], c["lastUpdatedOn"]): c for c in load_chunks()}
    older = [c for c in load_chunks() if (c["title"], c["lastUpdatedOn"]) not in done] if "--replace" in sys.argv else []
    todo = [s for s in latest_sources(load_seed()["sources"])
            if s["title"] not in SKIP_TITLES and (s["title"], s["lastUpdatedOn"]) not in done]
    with ThreadPoolExecutor(6) as pool:
        texts = list(pool.map(read, todo))
    # Menus and notices repeat on every page of a site, so drop lines seen on three or more web pages.
    web = [set(map(str.strip, t.split("\n"))) for s, t in zip(todo, texts) if ".pdf" not in s["url"]]
    repeated = {line for line, n in Counter(line for lines in web for line in lines).items() if n >= 3}
    result = [c for c in older if (c["title"], c["lastUpdatedOn"]) not in {(s["title"], s["lastUpdatedOn"]) for s in todo}]
    result += done.values()
    for source, text in zip(todo, texts):
        if ".pdf" not in source["url"]:
            text = "\n".join(line for line in text.split("\n") if line.strip() not in repeated)
        chunks, seen = [], set()
        for heading, body in sections(fix_glyphs(text)):
            for chunk in pack(body):
                if useful(chunk) and chunk not in seen:
                    seen.add(chunk)
                    chunks.append({"heading": heading, "text": chunk})
        result.append({"title": source["title"], "lastUpdatedOn": source["lastUpdatedOn"], "chunks": chunks})
        print(f"{len(chunks):4} {source['title']}")
    CHUNKS_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf8", newline="\n")
    print(sum(len(c["chunks"]) for c in result), "chunks in total")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()
