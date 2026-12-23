"""Behaviour checks: right fact, polite decline, or an honest 'not found'."""
import pytest

from chatterg.answer import sentence_count
from chatterg.db import load_seed

ANSWERED = [
    ("What is an exit load?", "₹99 per unit"),
    ("How long is my money locked in an ELSS fund?", "locked in for three years"),
    ("What is the minimum SIP for Parag Parikh Flexi Cap Fund?", "monthly SIP is ₹1,000"),
    ("What is a riskometer?", "risk-measuring tool"),
    ("What are the riskometer levels?", "six levels"),
    ("expense ratio of flexi cap", "1.04% for the Regular Plan and 0.52%"),
    ("expense ratio of the elss tax saver fund", "1.54% for the Regular Plan and 0.54%"),
    ("expense ratio of conservative hybrid", "0.54% for the Regular Plan and 0.24%"),
    ("expense ratio of parag parikh liquid fund", "0.17% for the Regular Plan and 0.09%"),
    ("exit load for conservative hybrid", "1.00% is payable"),
    ("exit load of parag parikh elss tax saver fund", "exit load is nil"),
    ("exit load of liquid fund", "from day 7 onwards"),
    ("flexi cap benchmark", "NIFTY 500 (TRI)"),
    ("How do I download my account statement?", "Request Statements"),
    ("how to download capital gains statement for flexi cap", "Capital Gain/Loss Statement"),
    ("Can I withdraw from the ELSS tax saver fund after 1 year?", "until completion of 3 years"),
    ("can I withdraw from flexi cap within 1 year", "2.00%"),
    ("when will I get my money after redeeming flexi cap", "within 3 working days"),
    ("lock in period of liquid fund", "no lock-in period"),
    ("how risky is the flexi cap fund", "very high risk"),
    ("how risky is the liquid fund", "low to moderate risk"),
    ("who manages flexi cap fund", "Rajeev Thakkar"),
    ("What is an AMC?", "Asset Management Company"),
    ("direct vs regular plan", "Direct Plans do not involve"),
    ("What is NAV?", "price of one unit"),
    ("whats TER", "complete cost of investing"),
    ("minimum investment in liquid fund", "Rs. 5,000"),
    ("why do funds charge exit load", "discourage short-term trading"),
]
DECLINED = [
    "Which fund is best for me?",
    "Should I invest in flexi cap?",
    "is flexi cap a good investment",
    "which fund has the lowest expense ratio",
    "Is it safe to invest in liquid fund?",
    "recommend a SIP",
    "should I sell my units now",
]
NOT_FOUND = [
    "What is the minimum SIP for this scheme?",
    "What is the lock-in for this scheme?",
    "exit load of HDFC flexi cap fund",
    "expense ratio of axis bluechip",
    "flexi cap returns last year",
    "NAV of flexi cap today",
    "compare flexi cap and liquid fund expense ratio",
    "how are mutual funds taxed",
    "who won the cricket world cup",
    "What is KYC?",
]


@pytest.mark.parametrize("question,expected", ANSWERED)
def test_answered(engine, question, expected):
    result = engine.answer(question)
    assert result["outcome"] == "answered"
    assert expected in result["answerText"]
    assert engine.seed.source(engine.seed.passage(result["passageId"])["sourceId"])["url"]


@pytest.mark.parametrize("question", DECLINED)
def test_declined(engine, question):
    result = engine.answer(question)
    assert result["outcome"] == "declined"
    assert "amfiindia.com" in engine.seed.source(result["educationalSourceId"])["url"]


@pytest.mark.parametrize("question", NOT_FOUND)
def test_not_found(engine, question):
    assert engine.answer(question) == {"outcome": "not_found"}


def test_source_data_follows_the_spec():
    seed = load_seed()
    assert 3 <= len(seed["schemes"]) <= 5
    assert 15 <= len(seed["sources"]) <= 25
    hosts = ("https://amc.ppfas.com/", "https://amc.ppfas.media/", "https://www.amfiindia.com/",
             "https://www.sebi.gov.in/", "https://investor.sebi.gov.in/")
    for source in seed["sources"]:
        assert source["url"].startswith(hosts) and source["passages"]
        for passage in source["passages"]:
            assert sentence_count(passage["text"]) <= 3, passage["text"]
    for scheme in seed["schemes"]:
        assert any(scheme["name"] in s["schemes"] for s in seed["sources"])
