"""Saved QuestionResults: a local SQLite file in development, Vercel Blob when hosted."""
import json
import os
import re
import sqlite3
import uuid
from pathlib import Path

from .db import ROOT

FIELDS = ("id", "questionText", "outcome", "answerText", "passageId", "educationalSourceId")
REQUIRED = {"answered": {"answerText", "passageId"}, "declined": {"educationalSourceId"}, "not_found": set()}


def check(result: dict) -> dict:
    """Enforce the 'required when' rules of the data model."""
    row = {field: result.get(field) for field in FIELDS}
    extra = {k for k in FIELDS[3:] if row[k] is not None}
    if not row["id"] or not row["questionText"] or extra != REQUIRED[row["outcome"]]:
        raise ValueError(f"invalid QuestionResult for outcome {row['outcome']}")
    return row


def valid_id(id_: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", id_))


def new_id() -> str:
    return str(uuid.uuid4())


class LocalStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS QuestionResult (
                  id TEXT PRIMARY KEY, questionText TEXT NOT NULL,
                  outcome TEXT NOT NULL CHECK (outcome IN ('answered','declined','not_found')),
                  answerText TEXT, passageId TEXT, educationalSourceId TEXT,
                  CHECK ((outcome = 'answered') = (answerText IS NOT NULL)),
                  CHECK ((outcome = 'answered') = (passageId IS NOT NULL)),
                  CHECK ((outcome = 'declined') = (educationalSourceId IS NOT NULL)))"""
            )

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def save(self, result: dict) -> None:
        row = check(result)
        with self._connect() as db:
            db.execute("INSERT INTO QuestionResult VALUES (?,?,?,?,?,?)", [row[f] for f in FIELDS])

    def get(self, id_: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM QuestionResult WHERE id = ?", (id_,)).fetchone()
        return dict(row) if row else None


class BlobStore:
    """One small private JSON file per result."""

    def save(self, result: dict) -> None:
        from vercel.blob import sync as blob

        row = check(result)
        body = json.dumps(row, ensure_ascii=False).encode()
        blob.put_blob(self._path(row["id"]), body, access="private", content_type="application/json")

    def get(self, id_: str) -> dict | None:
        from vercel.blob import BlobNotFoundError
        from vercel.blob import sync as blob

        try:
            return json.loads(blob.get_blob(self._path(id_), access="private").body)
        except BlobNotFoundError:
            return None

    @staticmethod
    def _path(id_: str) -> str:
        return f"results/{id_}.json"


def open_store():
    if os.environ.get("VERCEL"):
        return BlobStore()
    return LocalStore(Path(os.environ.get("RESULTS_DB", ROOT / "var" / "results.db")))
