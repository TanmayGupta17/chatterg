"""Behaviour checks: right fact, polite decline, or an honest 'not found'."""
import pytest

from chatterg.db import latest_sources, load_chunks, load_seed
from chatterg.llm import sentence_count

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
    "expense ratio of parag parikh large cap fund",
    "minimum redemption amount for flexi cap",  # only in the full document, so it needs the LLM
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


@pytest.mark.parametrize("question,expected", [
    ("what happens if a scheme is wound up", "In case of winding up"),
    ("what is a hybrid fund", "Hybrid funds invest in a mix"),
    ("what is a sectoral fund", "Sectoral fund invests"),
    ("how do I nominate someone in the flexi cap fund", "nomination facility"),
    ("what is the cut off time for liquid fund", "cut-off timings shall be observed"),
    ("does the flexi cap fund invest in foreign stocks", "stocks listed on overseas exchanges"),
    ("minimum redemption amount for flexi cap", "Minimum redemption amount"),
    ("what is ASBA", "ASBA is a facility"),
])
def test_the_right_chunk_is_found(engine, question, expected):
    assert engine.in_scope(question)
    assert any(expected in c["text"] for c in engine.find_chunks(question))


def test_chunks_of_one_scheme_never_reach_another(engine):
    general_or_liquid = {"general", engine.find_schemes("parag parikh liquid fund")[0]}
    assert {c["scheme"] for c in engine.find_chunks("what is the asset allocation of the liquid fund")} <= general_or_liquid


def test_chunks_hold_no_performance_data_and_match_a_source():
    import re

    known = {(s["title"], s["lastUpdatedOn"]) for s in load_seed()["sources"]}
    chunked = load_chunks()
    assert {(c["title"], c["lastUpdatedOn"]) for c in chunked} <= known
    assert len(chunked) == len(latest_sources(load_seed()["sources"])) - 1  # all but the factsheet
    for source in chunked:
        for chunk in source["chunks"]:
            assert not re.search(r"CAGR|XIRR|since inception|past performance", chunk["text"], re.I), chunk["text"]
