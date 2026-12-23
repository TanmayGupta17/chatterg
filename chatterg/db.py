"""Seed data (SQLite, read-only at runtime). The schema follows docs/data-model.md."""
import json
import sqlite3
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "chatterg.db"
SEED_PATH = ROOT / "data" / "sources.json"
CHUNKS_PATH = ROOT / "data" / "chunks.json"
NAMESPACE = uuid.UUID("6f1e0c1a-52a4-4c0e-9a51-0d8f3d8f7a10")

SCHEMA = """
CREATE TABLE Scheme (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE Source (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, lastUpdatedOn TEXT NOT NULL);
CREATE TABLE SchemeSource (
  schemeId TEXT NOT NULL REFERENCES Scheme(id),
  sourceId TEXT NOT NULL REFERENCES Source(id),
  PRIMARY KEY (schemeId, sourceId));
CREATE TABLE SourcePassage (
  id TEXT PRIMARY KEY, sourceId TEXT NOT NULL REFERENCES Source(id), text TEXT NOT NULL);
"""


def make_id(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "|".join(parts)))


def source_id(source: dict) -> str:
    """A new date makes a new Source row, so saved answers keep their old one."""
    return make_id("source", source["title"], source["lastUpdatedOn"])


def passage_id(source: dict, passage: dict) -> str:
    return make_id("passage", source_id(source), passage["key"])


def load_seed(path: Path = SEED_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf8"))


def load_chunks(path: Path = CHUNKS_PATH) -> list[dict]:
    """Chunks of the full documents, one entry per source version (see scripts/chunk_sources.py)."""
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else []


def chunk_id(source: dict, chunk: dict) -> str:
    return make_id("chunk", source_id(source), chunk["text"])


def latest_sources(sources: list[dict]) -> list[dict]:
    """Only the newest version of each source (matched by title) is searchable."""
    newest: dict[str, dict] = {}
    for source in sources:
        current = newest.get(source["title"])
        if current is None or source["lastUpdatedOn"] > current["lastUpdatedOn"]:
            newest[source["title"]] = source
    return list(newest.values())


def build_db(seed: dict, path: Path, chunked: list[dict] = ()) -> None:
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    for scheme in seed["schemes"]:
        db.execute("INSERT INTO Scheme VALUES (?, ?)", (make_id("scheme", scheme["name"]), scheme["name"]))
    for source in seed["sources"]:
        sid = source_id(source)
        db.execute(
            "INSERT INTO Source VALUES (?, ?, ?, ?)",
            (sid, source["title"], source["url"], source["lastUpdatedOn"]),
        )
        for name in source["schemes"]:
            db.execute("INSERT INTO SchemeSource VALUES (?, ?)", (make_id("scheme", name), sid))
        for passage in source["passages"]:
            db.execute(
                "INSERT INTO SourcePassage VALUES (?, ?, ?)",
                (passage_id(source, passage), sid, passage["text"]),
            )
    for source in chunked:
        for chunk in source["chunks"]:
            db.execute(
                "INSERT INTO SourcePassage VALUES (?, ?, ?)",
                (chunk_id(source, chunk), source_id(source), chunk["text"]),
            )
    db.commit()
    db.close()


class SeedData:
    def __init__(self, path: Path = DB_PATH):
        # immutable=1: the deployed filesystem is read-only
        uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
        self.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self.db.row_factory = sqlite3.Row

    def source(self, source_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM Source WHERE id = ?", (source_id,)).fetchone()
        return dict(row) if row else None

    def passage(self, passage_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM SourcePassage WHERE id = ?", (passage_id,)).fetchone()
        return dict(row) if row else None

    def latest_source_id(self, title: str) -> str:
        return self.db.execute(
            "SELECT id FROM Source WHERE title = ? ORDER BY lastUpdatedOn DESC LIMIT 1", (title,)
        ).fetchone()["id"]
