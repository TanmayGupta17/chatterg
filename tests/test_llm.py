"""The LLM step, with simulated replies: what is shown, and what is refused."""
import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

import app as web
from chatterg.answer import AnswerEngine
from chatterg.llm import GEMINI_MODEL, GEMINI_URL, LLMUnavailable, LLMWriter
from chatterg.store import LocalStore

WOUND_UP = "what happens if a scheme is wound up"


class FakeService:
    """Stands in for the LLM. `reply` gets the numbered passages and returns the message text."""

    def __init__(self, reply, status=200):
        self.reply, self.status, self.requests = reply, status, []

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        prompt = body["messages"][1]["content"]
        text = self.reply(prompt) if callable(self.reply) else self.reply
        return httpx.Response(self.status, json={"choices": [{"message": {"content": text}}]})


def with_llm(engine, service):
    writer = LLMWriter(GEMINI_URL, "test", GEMINI_MODEL, httpx.Client(transport=httpx.MockTransport(service)))
    return AnswerEngine(engine.seed, engine.search, writer)


def cite(words, quote, answer):
    """A reply that cites the passage containing `words`."""

    def reply(prompt):
        for number, text in re.findall(r"\[(\d+)\](.*?)(?=\n\n\[\d+\]|\n\nQuestion)", prompt, re.S):
            if words in text:
                return "```json\n" + json.dumps(
                    {"status": "answered", "passage": int(number), "quote": quote, "answer": answer}) + "\n```"
        raise AssertionError(f"no passage with {words!r}")

    return reply


QUOTE = "In case of winding up of a scheme, the proceeds of sale"


def test_answer_is_written_from_a_chunk(engine):
    answer = "The fund sells what the scheme owns and pays its debts first. The rest goes to investors."
    result = with_llm(engine, FakeService(cite("winding up of a scheme", QUOTE, answer))).answer(WOUND_UP)
    assert (result["outcome"], result["answerText"]) == ("answered", answer)
    assert "winding up" in engine.seed.passage(result["passageId"])["text"]


@pytest.mark.parametrize("quote,answer", [
    ("Investors always get all their money back", "You get your money back."),  # invented quote
    (QUOTE, "You are paid within 45 days."),  # number not in the source
    (QUOTE, "One. Two. Three. Four."),  # too long
    (QUOTE, "Money is returned. You should invest in another fund now."),  # advice
    (QUOTE, "See https://example.com for details."),  # link
    ("In case", "Money is returned."),  # quote too short to prove anything
])
def test_unsupported_answers_are_refused(engine, quote, answer):
    llm = with_llm(engine, FakeService(cite("winding up of a scheme", quote, answer)))
    assert llm.answer(WOUND_UP) == {"outcome": "not_found"}


@pytest.mark.parametrize("reply", ["", "Sorry, I can't.", "{}", '{"status": "answered"}', "[1]", '{"status": "answered", '
                                   '"passage": 99, "quote": "a b c d e", "answer": "x"}'])
def test_malformed_replies_are_refused(engine, reply):
    assert with_llm(engine, FakeService(reply)).answer(WOUND_UP) == {"outcome": "not_found"}
    assert with_llm(engine, FakeService(reply)).answer("What is NAV?")["answerText"].startswith("NAV (Net Asset Value)")


def test_scheme_figures_stay_word_for_word(engine):
    swapped = "The Direct Plan costs 1.04% and the Regular Plan costs 0.52%."  # right numbers, wrong plans
    reply = cite("1.04% for the Regular Plan", "base expense ratio is 1.04% for the Regular Plan", swapped)
    result = with_llm(engine, FakeService(reply)).answer("expense ratio of flexi cap")
    assert "1.04% for the Regular Plan and 0.52% for the Direct Plan" in result["answerText"]


def test_advice_missed_by_the_rules_is_declined(engine):
    result = with_llm(engine, FakeService('{"status": "advice"}')).answer("what is a hybrid fund and is it for someone like me")
    assert result["outcome"] == "declined"


def test_when_the_service_is_down(engine):
    llm = with_llm(engine, FakeService("", status=429))
    assert "₹99 per unit" in llm.answer("What is an exit load?")["answerText"]  # a checked fact still works
    with pytest.raises(LLMUnavailable):
        llm.answer(WOUND_UP)


def test_api_with_the_llm_on(engine, tmp_path, monkeypatch):
    service = FakeService("", status=429)
    store = LocalStore(tmp_path / "r.db")
    monkeypatch.setattr(web, "engine", lambda: with_llm(engine, service))
    monkeypatch.setattr(web, "store", lambda: store)
    web._recent.clear()
    client = TestClient(web.app)
    for private in ("My PAN is ABCDE1234F, what is NAV?", "call me on 98765 43210 about exit load"):
        assert client.post("/api/questions", json={"question": private}).status_code == 422
    assert service.requests == []  # personal data never leaves the app
    response = client.post("/api/questions", json={"question": WOUND_UP})
    assert (response.status_code, response.json()) == (503, {"error": "busy"})


def test_settings(monkeypatch):
    for name in ("GEMINI_API_KEY", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert LLMWriter.from_env() is None
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    writer = LLMWriter.from_env()
    assert writer.url == GEMINI_URL + "/chat/completions" and writer.options["model"] == GEMINI_MODEL
    web.page_html.cache_clear()
    assert 'data-ai="Google Gemini"' in web.page_html()
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "small-model")
    assert LLMWriter.from_env().options == {"model": "small-model"}
    web.page_html.cache_clear()
