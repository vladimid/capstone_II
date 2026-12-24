"""Knowledge base mechanics, with a fake embedder: no model or PDF needed."""

from datetime import date

import pytest

from lottery import knowledge
from lottery.knowledge import KnowledgeError, bm25, build_index, clean_page, load_sources, search, search_external, split

SOURCES = """
[[sources]]
id = "theory-doc"
title = "Theory"
author = "Me"
scope = "theory"
file = "theory.md"
stop_at = "JUNK"

[[sources]]
id = "old"
title = "Old rules"
author = "Me"
scope = "rules"
game = "uk-lotto"
file = "old.md"
effective_from = 2015-10-10
effective_to = 2026-06-06

[[sources]]
id = "new"
title = "New rules"
author = "Me"
scope = "rules"
game = "uk-lotto"
file = "new.md"
effective_from = 2026-06-07

[[sources]]
id = "absent"
title = "Absent"
author = "Me"
scope = "theory"
file = "absent.pdf"
download = "https://example.com/absent.pdf"
sections = [{ title = "All", first = 1, last = 2 }]
"""
FILLER = " This sentence is only here to make the passage long enough to be kept in the index."


@pytest.fixture
def kb(tmp_path, monkeypatch):
    class Letters:
        """Embeds a text as its letter counts."""

        def __call__(self, texts):
            return [[float(t.lower().count(c)) + 0.01 for c in "abcdefghijklmnopqrstuvwxyz"] for t in texts]

    monkeypatch.setattr(knowledge, "_embedder", Letters)
    (tmp_path / "sources.toml").write_text(SOURCES)
    (tmp_path / "theory.md").write_text(
        f"# Wheels\nA wheel has a 3 if 6 guarantee.{FILLER}\n\n## Odds\nOdds are odd.{FILLER}\nJUNK secret{FILLER}")
    (tmp_path / "old.md").write_text(f"# Prizes\nMatch 3 paid thirty pounds.{FILLER}")
    (tmp_path / "new.md").write_text(f"# Prizes\nMatch 3 pays ten pounds.{FILLER}")
    return tmp_path


def test_build_and_search_with_citations(kb):
    report = build_index(kb)
    assert report.chunks == {"theory-doc": 2, "old": 1, "new": 1}
    assert [s.id for s in report.missing] == ["absent"]
    result = search("3 if 6 guarantee", base=kb)
    assert result.passages[0].citation == "Me, Theory, Wheels"
    assert not result.stale
    assert not any("secret" in p.text for p in result.passages)


def test_theory_and_rules_stay_apart_and_rules_follow_the_date(kb):
    build_index(kb)
    assert {p.source for p in search("match 3 pounds", base=kb).passages} == {"theory-doc"}

    def rules(on, game="uk-lotto"):
        return [p.source for p in search("match 3", "rules", on=on, game=game, base=kb).passages]

    assert rules(date(2026, 6, 6)) == ["old"]
    assert rules(date(2026, 6, 7)) == ["new"]
    assert rules(date(2000, 1, 1)) == []
    assert rules(date(2026, 6, 7), "other-game") == []


def test_changed_documents_are_reported_and_rebuilt(kb):
    build_index(kb)
    (kb / "new.md").write_text(f"# Prizes\nMatch 3 pays eleven pounds.{FILLER}")
    assert search("match 3", "rules", base=kb).stale
    build_index(kb)
    fresh = search("match 3", "rules", on=date(2026, 12, 1), base=kb)
    assert not fresh.stale and "eleven" in fresh.passages[0].text


def test_unbuilt_index_says_what_to_run(kb):
    with pytest.raises(KnowledgeError, match="lottery kb build"):
        search("anything", base=kb)


@pytest.mark.parametrize("call", [
    lambda kb: search(" ", base=kb), lambda kb: search("x", "gossip", base=kb), lambda kb: search("x", limit=0, base=kb),
])
def test_bad_searches_are_rejected(kb, call):
    with pytest.raises(ValueError):
        call(kb)


@pytest.mark.parametrize(("old", "new", "message"), [
    ('author = "Me"\nscope = "theory"\nfile = "theory.md"', 'scope = "theory"\nfile = "theory.md"', "missing author"),
    ('id = "old"', 'id = "new"', "unique"),
    ("effective_from = 2026-06-07", "", "effective_from"),
    ('file = "old.md"', 'file = "old.docx"', "only .md and .pdf"),
    ("sections = [", "other = [", "page ranges"),
])
def test_bad_source_lists_are_rejected(kb, old, new, message):
    (kb / "sources.toml").write_text(SOURCES.replace(old, new, 1))
    with pytest.raises(KnowledgeError, match=message):
        load_sources(kb)


def test_long_text_is_split_without_losing_words(kb):
    words = [f"word{i}" for i in range(1000)]
    (kb / "theory.md").write_text("# Long\n" + " ".join(words))
    chunks = split(load_sources(kb)[0])
    assert all(len(c.text) <= knowledge.CHUNK_CHARS for c in chunks)
    assert " ".join(c.text for c in chunks).split() == words


def test_pdf_text_cleanup():
    assert clean_page("5.1. IMPORTANT DISTRIBUTIONS 193\nWe deﬁne a distri-\nbution") == "We define a distribution"


def test_keyword_search_prefers_exact_terms():
    scores = bm25("3 if 6 wheels", ["a 3 if 6 wheel", "a 4 if 5 wheel", "nothing here"])
    assert scores[0] > scores[1] > scores[2] == 0


def test_shipped_lists_are_valid():
    sources = load_sources(knowledge.DEFAULT_DIR)
    assert all(s.path.is_file() for s in sources if s.path.suffix == ".md")
    links = search_external("gambling help", knowledge.DEFAULT_DIR)
    assert any("nhs.uk" in x.url for x in links)
    assert search_external("xylophone", knowledge.DEFAULT_DIR) == ()
