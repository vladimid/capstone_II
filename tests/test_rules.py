from datetime import date

import pytest

from lottery.rules import RulesError, available_games, load_game, parse_game


def minimal_game(**version_overrides):
    version = {
        "label": "v1",
        "effective_from": date(2020, 1, 1),
        "price_per_line": 1.0,
        "main": {"pool": 10, "drawn": 3, "picks": 3},
        "tiers": [{"name": "Jackpot", "main": 3, "prize": {"kind": "jackpot"}}],
    }
    version.update(version_overrides)
    return {"id": "test", "name": "Test", "currency": "GBP", "versions": [version]}


def test_uk_lotto_is_available():
    assert "uk-lotto" in available_games()


def test_version_selected_by_date():
    game = load_game("uk-lotto")
    assert game.rules_on(date(2026, 6, 6)).rounds_per_line == 1
    assert game.rules_on(date(2026, 6, 7)).rounds_per_line == 2
    assert game.rules_on(date(2030, 1, 1)).label == "Two-round Lotto"


def test_date_before_first_version_is_rejected():
    with pytest.raises(RulesError, match="No UK Lotto rules"):
        load_game("uk-lotto").rules_on(date(2010, 1, 1))


def test_unknown_game_is_rejected():
    with pytest.raises(RulesError, match="Unknown game"):
        load_game("no-such-lottery")


def test_bonus_tier_without_bonus_draw_is_rejected():
    tiers = [{"name": "X", "main": 2, "bonus": 1, "prize": {"kind": "fixed", "amount": 5}}]
    with pytest.raises(RulesError, match="has none"):
        parse_game(minimal_game(tiers=tiers))


def test_overlapping_tiers_are_rejected():
    tiers = [
        {"name": "A", "main": 2, "prize": {"kind": "fixed", "amount": 5}},
        {"name": "B", "main": 2, "prize": {"kind": "fixed", "amount": 6}},
    ]
    with pytest.raises(RulesError, match="overlap"):
        parse_game(minimal_game(tiers=tiers))


def test_fixed_prize_needs_amount():
    tiers = [{"name": "A", "main": 2, "prize": {"kind": "fixed"}}]
    with pytest.raises(RulesError, match="needs amount"):
        parse_game(minimal_game(tiers=tiers))


def test_overlapping_versions_are_rejected():
    data = minimal_game()
    second = dict(data["versions"][0], label="v2", effective_from=date(2021, 1, 1))
    data["versions"].append(second)  # first version has no end date, so they overlap
    with pytest.raises(RulesError, match="overlap"):
        parse_game(data)
