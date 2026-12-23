"""Turn a question into exactly one result: answered, declined or not_found."""
import re

from .db import SeedData, load_seed, make_id
from .rules import OTHER_FUND_HOUSE, OUT_OF_SCOPE, UNNAMED_SCHEME, find_topic, is_advice
from .search import GENERAL, PassageSearch

EDUCATIONAL_SOURCE = "AMFI investor booklet"
MIN_SCORE = 0.65  # no recognised topic: the passage itself must match closely
MIN_TOPIC_SCORE = 0.30
# Processes that work the same way for every scheme.
SHARED_TOPICS = {"statement", "cas", "complaint"}


def sentence_count(text: str) -> int:
    return len(re.findall(r"[.!?](?=\s+[A-Z]|\s*$)", text.replace("etc. ", "etc "))) or 1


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

    def retrieve(self, question: str) -> list[dict]:
        schemes = self.find_schemes(question)
        if OUT_OF_SCOPE.search(question) or OTHER_FUND_HOUSE.search(question) or len(schemes) > 1:
            return []
        if not schemes and UNNAMED_SCHEME.search(question):
            return []
        topic = find_topic(self.without_scheme_names(question))
        scope = schemes if schemes and topic not in SHARED_TOPICS else [GENERAL]
        passages = self.search.query(question, scope)
        if topic:
            wanted = self.passage_topics(topic, bool(schemes), question)
            matches = [p for p in passages if p["topic"] in wanted and p["score"] >= MIN_TOPIC_SCORE]
            return sorted(matches, key=lambda p: wanted.index(p["topic"]))
        return [p for p in passages if p["score"] >= MIN_SCORE]

    def answer(self, question: str) -> dict:
        """Return the outcome fields of a QuestionResult. Unused fields are left out."""
        if is_advice(question):
            return {
                "outcome": "declined",
                "educationalSourceId": self.seed.latest_source_id(EDUCATIONAL_SOURCE),
            }
        passages = self.retrieve(question)
        if not passages:
            return {"outcome": "not_found"}
        best = passages[0]
        # The passage is the default answer: it is source text and at most three sentences.
        text = best["text"]
        if self.writer:
            text = self.writer.rewrite(question, best["text"]) or text
        return {"outcome": "answered", "answerText": text, "passageId": best["id"]}
