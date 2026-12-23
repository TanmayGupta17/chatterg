import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def engine():
    from chatterg.answer import AnswerEngine
    from chatterg.db import SeedData
    from chatterg.search import PassageSearch

    return AnswerEngine(SeedData(), PassageSearch())
