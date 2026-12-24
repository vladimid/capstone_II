from datetime import date

import pytest

from lottery.rules import load_game


@pytest.fixture(scope="session")
def rules():
    """Current two-round UK Lotto rules, pinned to a date."""
    return load_game("uk-lotto").rules_on(date(2026, 12, 1))
