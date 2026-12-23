import json

import httpx
import pytest
from fastapi.testclient import TestClient

import app as web
from chatterg.answer import AnswerEngine
from chatterg.db import SeedData, build_db, load_seed
from chatterg.llm import LLMWriter
from chatterg.search import PassageSearch, build_index
from chatterg.store import LocalStore, check


@pytest.fixture
def client(tmp_path, engine, monkeypatch):
    store = LocalStore(tmp_path / "results.db")
    monkeypatch.setattr(web, "engine", lambda: engine)
    monkeypatch.setattr(web, "store", lambda: store)
    web._recent.clear()
    client = TestClient(web.app)
    client.store = store
    return client


def count(store):
    with store._connect() as db:
        return db.execute("SELECT count(*) FROM QuestionResult").fetchone()[0]


def test_link_reopens_the_same_result(client):
    for question in ("What is an exit load?", "Which fund is best for me?", "What is KYC?"):
        made = client.post("/api/questions", json={"question": question})
        assert made.status_code == 201
        assert client.get(f"/api/questions/{made.json()['id']}").json() == made.json()
        assert client.get(f"/q/{made.json()['id']}").status_code == 200


def test_personal_data_is_never_saved(client):
    response = client.post("/api/questions", json={"question": "exit load, my PAN is ABCDE1234F"})
    assert (response.status_code, response.json()) == (422, {"error": "personal_data"})
    assert count(client.store) == 0


def test_bad_input(client):
    assert client.post("/api/questions", json={"question": "  "}).status_code == 422
    assert client.post("/api/questions", json={"question": "x" * 301}).status_code == 422
    assert client.get("/api/questions/not-an-id").status_code == 404
    assert client.get("/api/questions/00000000-0000-0000-0000-000000000000").status_code == 404


def test_rate_limit(client):
    codes = [client.post("/api/questions", json={"question": "What is NAV?"}).status_code for _ in range(21)]
    assert codes == [201] * 20 + [429]


def test_result_rules():
    base = {"id": "1", "questionText": "q"}
    check({**base, "outcome": "not_found"})
    for bad in ({"outcome": "answered", "answerText": "a"}, {"outcome": "declined"},
                {"outcome": "not_found", "answerText": "a"}):
        with pytest.raises(ValueError):
            check({**base, **bad})


def test_old_link_keeps_its_date_after_a_source_update(client, tmp_path, monkeypatch):
    question = {"question": "What is an exit load?"}
    old = client.post("/api/questions", json=question).json()

    seed = load_seed()
    booklet = next(s for s in seed["sources"] if s["title"] == "AMFI investor booklet")
    updated = json.loads(json.dumps(booklet))
    updated["lastUpdatedOn"] = "2027-01-15"
    seed["sources"].append(updated)
    build_db(seed, tmp_path / "new.db")
    build_index(seed, tmp_path / "new-index")
    newer = AnswerEngine(SeedData(tmp_path / "new.db"), PassageSearch(tmp_path / "new-index"))
    monkeypatch.setattr(web, "engine", lambda: newer)

    assert client.get(f"/api/questions/{old['id']}").json() == old
    assert old["source"]["lastUpdatedOn"] == "2026-09-17"
    assert client.post("/api/questions", json=question).json()["source"]["lastUpdatedOn"] == "2027-01-15"


PASSAGE = "The minimum monthly SIP is ₹1,000."


@pytest.mark.parametrize("reply,accepted", [
    ("You need at least ₹1,000 a month.", True),
    ("You need at least ₹500 a month.", False),  # number not in the source
    ("One. Two. Three. It is ₹1,000.", False),  # too long
    ("₹1,000 a month. You should invest now.", False),  # advice
    ("NONE", False),
])
def test_llm_reply_is_checked(reply, accepted):
    transport = httpx.MockTransport(
        lambda _: httpx.Response(200, json={"choices": [{"message": {"content": reply}}]}))
    writer = LLMWriter("https://llm.test/v1", "test", "m", httpx.Client(transport=transport))
    assert writer.rewrite("q", PASSAGE) == (reply if accepted else None)


def test_llm_failure_falls_back_to_the_source_text():
    transport = httpx.MockTransport(lambda _: httpx.Response(500))
    assert LLMWriter("https://llm.test/v1", "t", "m", httpx.Client(transport=transport)).rewrite("q", PASSAGE) is None
