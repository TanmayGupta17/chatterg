"""ChromaDB passage search with a small local embedding model (MiniLM, quantised)."""
import shutil
import tempfile
from pathlib import Path

import chromadb
import numpy as np
import onnxruntime
from chromadb.config import Settings
from tokenizers import Tokenizer

from .db import ROOT, chunk_id, latest_sources, make_id, passage_id, source_id

MODEL_DIR = ROOT / "data" / "model"
INDEX_DIR = ROOT / "data" / "chroma"
COLLECTION = "passages"
GENERAL = "general"
MAX_TOKENS = 256
FACT, CHUNK = "fact", "chunk"  # checked by hand, or split automatically from the full document


class Embedder:
    def __init__(self):
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.session = onnxruntime.InferenceSession(
            str(MODEL_DIR / "model_quantized.onnx"), providers=["CPUExecutionProvider"]
        )

    def __call__(self, texts: list[str]) -> list[list[float]]:
        # One at a time: dynamic quantisation makes a vector depend on its batch.
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        encoded = self.tokenizer.encode(text)
        ids = np.array([encoded.ids[:MAX_TOKENS]], dtype=np.int64)
        mask = np.array([encoded.attention_mask[:MAX_TOKENS]], dtype=np.int64)
        hidden = self.session.run(
            None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        )[0][0]
        vector = (hidden * mask[0][:, None]).sum(axis=0) / mask.sum()
        return (vector / np.linalg.norm(vector)).tolist()


def open_client(path: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(str(path), settings=Settings(anonymized_telemetry=False))


def passage_scheme(source: dict, passage: dict) -> str:
    """A factsheet covers many schemes; each of its passages names the one it is about."""
    if not source["schemes"]:
        return GENERAL
    names = [name for name in source["schemes"] if name in passage["text"]]
    if len(names) != 1:
        raise ValueError(f"{source['title']} / {passage['key']} must name exactly one scheme")
    return make_id("scheme", names[0])


def build_index(seed: dict, path: Path, chunked: list[dict] = ()) -> int:
    if path.exists():
        shutil.rmtree(path)
    collection = open_client(path).create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}, embedding_function=None
    )
    ids, documents, metadatas, inputs = [], [], [], []
    chunks = {source_id(c): c["chunks"] for c in chunked}
    for source in latest_sources(seed["sources"]):
        for passage in source["passages"]:
            ids.append(passage_id(source, passage))
            documents.append(passage["text"])
            metadatas.append(
                {
                    "sourceId": source_id(source),
                    "scheme": passage_scheme(source, passage),
                    "topic": passage["topic"],
                    "kind": FACT,
                    "about": source["title"],
                }
            )
            # Search hints help matching only. They are never shown as an answer.
            inputs.append(f"{passage['searchHints']} {passage['text']}")
        for chunk in chunks.get(source_id(source), []):
            if len(source["schemes"]) > 1:
                raise ValueError(f"{source['title']}: can't tell which scheme a chunk is about")
            about = f"{source['title']}: {chunk['heading']}" if chunk["heading"] else source["title"]
            ids.append(chunk_id(source, chunk))
            documents.append(chunk["text"])
            metadatas.append(
                {
                    "sourceId": source_id(source),
                    "scheme": make_id("scheme", source["schemes"][0]) if source["schemes"] else GENERAL,
                    "topic": "",
                    "kind": CHUNK,
                    "about": about,
                }
            )
            # The scheme filter already picks the fund. Its name in the vector would drown out the topic.
            topic_text = f"{chunk['heading']}\n{chunk['text']}"
            for name in source["schemes"]:
                topic_text = topic_text.replace(name, "the scheme")
            inputs.append(topic_text)
    collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=Embedder()(inputs))
    return len(ids)


class PassageSearch:
    def __init__(self, path: Path = INDEX_DIR):
        # ChromaDB needs a writable folder, and the deployed one is read-only.
        self.workdir = Path(tempfile.mkdtemp(prefix="chroma-"))
        shutil.copytree(path, self.workdir, dirs_exist_ok=True)
        self.collection = open_client(self.workdir).get_collection(COLLECTION, embedding_function=None)
        self.embed = Embedder()

    def query(self, question: str, schemes: list[str], kind: str = FACT, limit: int = 8) -> list[dict]:
        found = self.collection.query(
            query_embeddings=self.embed([question]),
            n_results=limit,
            where={"$and": [{"scheme": {"$in": schemes}}, {"kind": kind}]},
        )
        return [
            {"id": id_, "text": text, "score": 1 - distance, **meta}
            for id_, text, distance, meta in zip(
                found["ids"][0], found["documents"][0], found["distances"][0], found["metadatas"][0]
            )
        ]
