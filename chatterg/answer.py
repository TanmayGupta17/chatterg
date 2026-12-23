"""Turn a question into exactly one result: answered, declined or not_found."""
import re

from .db import SeedData, load_seed, make_id
from .llm import LLMUnavailable
from .rules import (
    OTHER_FUND_HOUSE,
    OTHER_PPFAS_SCHEME,
    OUT_OF_SCOPE,
    PPFAS,
    UNNAMED_SCHEME,
    find_topic,
    is_advice,
)
from .search import CHUNK, FACT, GENERAL, PassageSearch

EDUCATIONAL_SOURCE = "AMFI investor booklet"
MIN_SCORE = 0.65  # no recognised topic: the passage itself must match closely
MIN_TOPIC_SCORE = 0.30
MIN_CHUNK_SCORE = 0.25  # only drops the unrelated; the model judges the rest
MAX_CHUNKS = 6
# Processes that work the same way for every scheme.
SHARED_TOPICS = {"statement", "cas", "complaint"}


class AnswerEngine:
    def __init__(self, seed: SeedData, search: PassageSearch, writer=None):
        self.seed = seed
        self.search = search
        self.writer = writer  # optional LLM, see llm.py
        self.schemes = [
            (make_id("scheme", s["name"]), [s["name"].lower(), *s["aliases"]]) for s in load_seed()["schemes"]
        ]

    def find_schemes(self, question: str) -> list[str]:
        text = question.lower()
        return [id_ for id_, names in self.schemes if any(re.search(rf"\b{re.escape(n)}", text) for n in names)]

    def without_scheme_names(self, question: str) -> str:
        """'ELSS Tax Saver Fund' names a scheme; it is not a question about tax."""
        text = question.lower()
        for _, names in self.schemes:
            for name in names:
                text = re.sub(rf"\b{re.escape(name)}( fund)?\b", " ", text)
        return text

    @staticmethod
    def passage_topics(topic: str, has_scheme: bool, question: str) -> list[str]:
        """Which passage topics can answer this question topic, best first."""
        if topic == "early_exit":
            if has_scheme:
                return ["lock_in", "exit_load"]
            return ["lock_in"] if "elss" in question.lower() else ["exit_load"]
        if has_scheme:
            return [{"sip": "min_sip", "scheme_risk": "riskometer"}.get(topic, topic)]
        return [topic]

    def in_scope(self, question: str) -> bool:
        schemes = self.find_schemes(question)
        if OUT_OF_SCOPE.search(question) or OTHER_FUND_HOUSE.search(question) or len(schemes) > 1:
            return False
        if OTHER_PPFAS_SCHEME.search(question) and (PPFAS.search(question) or find_topic(question)):
            return False
        return bool(schemes) or not UNNAMED_SCHEME.search(question)

    def find_facts(self, question: str) -> list[dict]:
        """Hand-checked passages on the right scheme and topic."""
        schemes = self.find_schemes(question)
        topic = find_topic(self.without_scheme_names(question))
        scope = schemes if schemes and topic not in SHARED_TOPICS else [GENERAL]
        passages = self.search.query(question, scope, FACT)
        if topic:
            wanted = self.passage_topics(topic, bool(schemes), question)
            matches = [p for p in passages if p["topic"] in wanted and p["score"] >= MIN_TOPIC_SCORE]
            return sorted(matches, key=lambda p: wanted.index(p["topic"]))
        return [p for p in passages if p["score"] >= MIN_SCORE]

    def find_chunks(self, question: str) -> list[dict]:
        """Parts of the full documents: the scheme's own first, then the general guides."""
        chunks = self.search.query(question, [GENERAL], CHUNK, MAX_CHUNKS)
        if schemes := self.find_schemes(question):
            topic_only = f"{self.without_scheme_names(question)} the scheme"
            chunks = self.search.query(topic_only, schemes, CHUNK, MAX_CHUNKS) + chunks[:2]
        return [c for c in chunks if c["score"] >= MIN_CHUNK_SCORE]

    def answer(self, question: str) -> dict:
        """Return the outcome fields of a QuestionResult. Unused fields are left out."""
        if is_advice(question):
            return self._declined()
        if not self.in_scope(question):
            return {"outcome": "not_found"}
        facts = self.find_facts(question)
        # A checked fact is at most three sentences, so it can be shown as it is.
        fallback = self._answered(facts[0]) if facts else {"outcome": "not_found"}
        if not self.writer:
            return fallback
        passages = facts[:2] + self.find_chunks(question)
        if not passages:
            return fallback
        try:
            reply = self.writer.write(question, passages)
        except LLMUnavailable:
            if facts:
                return fallback
            raise  # "not found" would be untrue: the documents were never read
        if reply["status"] == "advice":
            return self._declined()
        if reply["status"] != "answered":
            return fallback
        chosen = reply["passage"]
        # Scheme figures are shown word for word, so the model can't mix up plans or conditions.
        if chosen["kind"] == FACT and chosen["scheme"] != GENERAL:
            return self._answered(chosen)
        return self._answered(chosen, reply["answer"])

    def _declined(self) -> dict:
        return {"outcome": "declined", "educationalSourceId": self.seed.latest_source_id(EDUCATIONAL_SOURCE)}

    @staticmethod
    def _answered(passage: dict, text: str | None = None) -> dict:
        return {"outcome": "answered", "answerText": text or passage["text"], "passageId": passage["id"]}
