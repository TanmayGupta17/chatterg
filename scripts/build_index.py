"""Rebuild data/chatterg.db and data/chroma from data/sources.json and data/chunks.json."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chatterg.db import DB_PATH, build_db, load_chunks, load_seed  # noqa: E402
from chatterg.search import INDEX_DIR, build_index  # noqa: E402

if __name__ == "__main__":
    seed = load_seed()
    chunks = load_chunks()
    build_db(seed, DB_PATH, chunks)
    print(f"{len(seed['sources'])} sources stored, {build_index(seed, INDEX_DIR, chunks)} passages indexed")
