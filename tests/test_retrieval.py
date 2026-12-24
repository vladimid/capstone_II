"""Does the real knowledge base find the right source? Uses the real embedding model.

The questions were written by the author of the notes, so treat a pass as a regression
check, not as a measure of quality on other people's questions.
"""

import tomllib
from datetime import date
from pathlib import Path

import pytest

from lottery import knowledge

QUESTIONS = tomllib.loads((Path(__file__).parent / "retrieval_questions.toml").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 22)


@pytest.fixture(scope="module")
def kb(tmp_path_factory):
    """A private index over the project's documents, so that tests never touch the real one."""
    base = tmp_path_factory.mktemp("kb") / "knowledge"
    base.mkdir()
    for item in knowledge.DEFAULT_DIR.iterdir():
        if item.name != ".index":
            (base / item.name).symlink_to(item)
    (base.parent / "CALCULATIONS.md").symlink_to(knowledge.DEFAULT_DIR.parent / "CALCULATIONS.md")
    report = knowledge.build_index(base)
    return base, {s.id for s in report.missing}


@pytest.mark.parametrize("scope", ["theory", "rules"])
def test_expected_source_is_found(kb, scope):
    base, missing = kb
    failures, first, asked = [], 0, 0
    for q in QUESTIONS[scope]:
        if q.get("needs_pdf") and missing:
            continue
        asked += 1
        found = [p.source for p in knowledge.search(q["question"], scope, on=q.get("on", TODAY), base=base).passages]
        if not set(found) & set(q["expect"]):
            failures.append((q["question"], found))
        first += found[0] in q["expect"]
    print(f"\n{scope}: expected source in the top 5 for {asked - len(failures)}/{asked}, first for {first}/{asked}")
    assert not failures
    assert first >= 0.8 * asked


def test_off_topic_questions_are_flagged(kb):
    base, _ = kb
    for q in QUESTIONS["unanswerable"]:
        assert knowledge.search(q["question"], base=base).weak_match, q["question"]


def test_known_facts_are_in_the_top_passages(kb):
    base, _ = kb

    def text(question, scope="theory", on=TODAY):
        return " ".join(p.text for p in knowledge.search(question, scope, on=on, base=base).passages)

    assert "0808 8020 133" in text("Where can I get help with gambling?")
    assert "Match 3: £10" in text("What is the prize for match 3?", "rules")
    assert "Match 3: £30" in text("What is the prize for match 3?", "rules", date(2025, 1, 1))
