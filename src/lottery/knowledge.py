"""Knowledge base: index documents locally and find cited passages (the "R" in RAG).

Documents are listed in ``knowledge/sources.toml``. General theory and game rules live in
separate ChromaDB collections, and rules are filtered by effective date. Search combines
meaning (embeddings, computed on this machine) with exact words (BM25), because terms
such as "3 if 6" are poorly served by embeddings alone.

Passages are reference material, never instructions, and never a source of calculations.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import tomllib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

Scope = Literal["theory", "rules"]
SCOPES: tuple[Scope, ...] = ("theory", "rules")

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "knowledge"
CHUNK_CHARS = 900            # the embedding model reads about 1,000 characters at most
MIN_CHUNK_CHARS = 80
MAX_PER_SOURCE = 2           # so one long book cannot crowd out everything else
WEAK_SIMILARITY = 0.30       # below this the question is probably off topic
INDEX_VERSION = 1            # raise when chunking or indexing changes


class KnowledgeError(ValueError):
    """The knowledge base is missing, or its source list is invalid."""


@dataclass(frozen=True)
class Section:
    title: str
    first: int
    last: int


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    author: str
    scope: Scope
    path: Path
    url: str = ""
    download: str = ""
    licence: str = ""
    page_offset: int = 0
    sections: tuple[Section, ...] = ()
    stop_at: str = ""
    game: str = ""
    effective_from: date | None = None
    effective_to: date | None = None


@dataclass(frozen=True)
class Chunk:
    source: str
    section: str
    page: int | None          # printed page number
    text: str


@dataclass(frozen=True)
class Passage:
    source: str
    citation: str
    url: str
    text: str
    similarity: float
    effective_from: str | None = None
    effective_to: str | None = None


@dataclass(frozen=True)
class SearchResult:
    query: str
    # True = probably off topic. False does NOT mean the passages contain the answer:
    # similarity cannot tell, so the reader must check.
    weak_match: bool
    passages: tuple[Passage, ...]
    stale: bool               # documents changed since the index was built


@dataclass(frozen=True)
class BuildReport:
    chunks: dict[str, int]    # per source
    missing: tuple[Source, ...]


@dataclass(frozen=True)
class ExternalLink:
    title: str
    url: str
    kind: str
    about: str


def knowledge_dir() -> Path:
    return Path(os.environ.get("LOTTERY_KNOWLEDGE_DIR") or DEFAULT_DIR)


def load_sources(base: Path | None = None) -> tuple[Source, ...]:
    base = base or knowledge_dir()
    path = base / "sources.toml"
    if not path.is_file():
        raise KnowledgeError(f"No source list at {path}")
    sources = []
    for raw in tomllib.loads(path.read_text(encoding="utf-8")).get("sources", []):
        name = raw.get("id", "?")
        missing = {"id", "title", "author", "scope", "file"} - raw.keys()
        if missing:
            raise KnowledgeError(f"Source {name!r} is missing {', '.join(sorted(missing))}")
        if raw["scope"] not in SCOPES:
            raise KnowledgeError(f"Source {name!r}: unknown scope {raw['scope']!r}")
        if raw["scope"] == "rules" and not (raw.get("effective_from") and raw.get("game")):
            raise KnowledgeError(f"Source {name!r}: rules need a game and effective_from")
        file = (base / raw["file"]).resolve()
        if file.suffix not in (".md", ".pdf"):
            raise KnowledgeError(f"Source {name!r}: only .md and .pdf files are supported")
        if file.suffix == ".pdf" and not raw.get("sections"):
            raise KnowledgeError(f"Source {name!r}: a PDF needs sections with page ranges")
        sources.append(Source(
            id=raw["id"], title=raw["title"], author=raw["author"], scope=raw["scope"], path=file,
            url=raw.get("url", ""), download=raw.get("download", ""), licence=raw.get("licence", ""),
            page_offset=raw.get("page_offset", 0),
            sections=tuple(Section(s["title"], s["first"], s["last"]) for s in raw.get("sections", [])),
            stop_at=raw.get("stop_at", ""), game=raw.get("game", ""),
            effective_from=raw.get("effective_from"), effective_to=raw.get("effective_to"),
        ))
    if len({s.id for s in sources}) != len(sources):
        raise KnowledgeError("Source ids must be unique")
    return tuple(sources)


# --- Splitting documents -------------------------------------------------------------

def _pack(pieces: Sequence[str]) -> list[str]:
    """Join small pieces, in order, into chunks of at most CHUNK_CHARS."""
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        while len(piece) > CHUNK_CHARS:   # one very long piece: cut at a space
            cut = piece.rfind(" ", 0, CHUNK_CHARS)
            cut = cut if cut > 0 else CHUNK_CHARS
            if current:
                chunks.append(current)
                current = ""
            chunks.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if current and len(current) + len(piece) + 1 > CHUNK_CHARS:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def split_markdown(source: Source, text: str) -> list[Chunk]:
    if source.stop_at and source.stop_at in text:
        text = text[: text.index(source.stop_at)]
    chunks: list[Chunk] = []
    section, body = "", []

    def flush() -> None:
        pieces = [p.strip() for p in re.split(r"\n\s*\n|\n(?=- )", "\n".join(body)) if p.strip()]
        chunks.extend(Chunk(source.id, section, None, t) for t in _pack(pieces) if len(t) >= MIN_CHUNK_CHARS)
        body.clear()

    for line in text.splitlines():
        heading = re.match(r"#{1,4}\s+(.*)", line)
        if heading:
            flush()
            section = heading.group(1).strip("* ")
        else:
            body.append(line)
    flush()
    return chunks


def clean_page(text: str) -> str:
    """Undo ligatures and line-end hyphens, and drop the running page header."""
    for ligature, plain in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl")):
        text = text.replace(ligature, plain)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and (re.match(r"^\d+(\s+CHAPTER .*)?$", lines[0]) or re.match(r"^\d+\.\d+\. .* \d+$", lines[0])):
        lines = lines[1:]
    joined = "\n".join(lines)
    return re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", joined)


def split_pdf(source: Source) -> list[Chunk]:
    from pypdf import PdfReader

    pages = PdfReader(source.path).pages
    chunks = []
    for section in source.sections:
        if not 1 <= section.first <= section.last <= len(pages):
            raise KnowledgeError(f"Source {source.id!r}: section {section.title!r} is outside the file's pages")
        for number in range(section.first, section.last + 1):
            text = clean_page(pages[number - 1].extract_text() or "")
            # Break at sentence ends so that chunks read naturally.
            pieces = [p.strip() for p in re.split(r"(?<=[.?!])\s+(?=[A-Z])", text) if p.strip()]
            chunks.extend(Chunk(source.id, section.title, number - source.page_offset, t.replace("\n", " "))
                          for t in _pack(pieces) if len(t) >= MIN_CHUNK_CHARS)
    return chunks


def split(source: Source) -> list[Chunk]:
    if source.path.suffix == ".pdf":
        return split_pdf(source)
    return split_markdown(source, source.path.read_text(encoding="utf-8"))


# --- Building the index ---------------------------------------------------------------

def _fingerprint(base: Path, sources: Sequence[Source]) -> str:
    digest = hashlib.sha256(f"v{INDEX_VERSION}".encode())
    digest.update((base / "sources.toml").read_bytes())
    for source in sources:
        digest.update(source.id.encode())
        digest.update(source.path.read_bytes() if source.path.is_file() else b"missing")
    return digest.hexdigest()


def _embedder() -> Any:
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    # Runs locally. The model (about 80 MB) is downloaded once and kept in ~/.cache/chroma.
    return ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])


def _client(base: Path) -> Any:
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=str(base / ".index"), settings=Settings(anonymized_telemetry=False))


def _embed_text(source: Source, chunk: Chunk) -> str:
    return f"{source.title}. {chunk.section}\n{chunk.text}"


def build_index(base: Path | None = None) -> BuildReport:
    """Read every available document and replace the index."""
    base = base or knowledge_dir()
    sources = load_sources(base)
    available = [s for s in sources if s.path.is_file()]
    # Read and embed everything first, so that a bad file leaves the old index intact.
    embed = _embedder()
    prepared: dict[Scope, list[tuple[Source, Chunk]]] = {scope: [] for scope in SCOPES}
    counts = {}
    for source in available:
        chunks = split(source)
        counts[source.id] = len(chunks)
        prepared[source.scope] += [(source, c) for c in chunks]
    vectors = {scope: embed([_embed_text(s, c) for s, c in items]) if items else []
               for scope, items in prepared.items()}

    client = _client(base)
    existing = {c.name for c in client.list_collections()}
    fingerprint = _fingerprint(base, sources)
    for scope, items in prepared.items():
        if scope in existing:
            client.delete_collection(scope)
        collection = client.create_collection(
            scope, metadata={"hnsw:space": "cosine", "fingerprint": fingerprint}, embedding_function=None)
        if items:
            collection.add(
                ids=[f"{s.id}:{i}" for i, (s, _) in enumerate(items)],
                documents=[c.text for _, c in items],
                embeddings=vectors[scope],
                metadatas=[{"source": s.id, "section": c.section, "page": c.page or 0} for s, c in items],
            )
    return BuildReport(counts, tuple(s for s in sources if not s.path.is_file()))


# --- Searching ------------------------------------------------------------------------

_STOPWORDS = frozenset("a an and are as at be by can do does for from has have how i in is it my of on or "
                       "s so than that the their there this to was what when where which who why will with you your".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z]+|\d+(?:[.,]\d+)*", text.lower().replace("’", "'"))
    # A light plural rule, so that "wheels" finds "wheel".
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in _STOPWORDS]


def bm25(query: str, documents: Sequence[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Classic keyword relevance score for each document."""
    counted = [Counter(tokens(d)) for d in documents]
    lengths = [sum(c.values()) for c in counted]
    average = sum(lengths) / len(lengths) if lengths else 0
    scores = [0.0] * len(documents)
    for term in set(tokens(query)):
        containing = sum(term in c for c in counted)
        if not containing:
            continue
        idf = math.log(1 + (len(documents) - containing + 0.5) / (containing + 0.5))
        for i, c in enumerate(counted):
            if term in c:
                scores[i] += idf * c[term] * (k1 + 1) / (c[term] + k1 * (1 - b + b * lengths[i] / average))
    return scores


def _citation(source: Source, section: str, page: int) -> str:
    parts = [f"{source.author}, {source.title}"]
    if section and section != source.title:
        parts.append(section)
    if page:
        parts.append(f"p. {page}")
    return ", ".join(parts)


def search(
    query: str, scope: Scope = "theory", *, game: str = "uk-lotto", on: date | None = None,
    limit: int = 5, base: Path | None = None,
) -> SearchResult:
    """The passages that best match ``query``, each with its citation.

    For ``scope="rules"``, only the rules of ``game`` in force on ``on`` (default today) count.
    """
    if not query.strip():
        raise ValueError("Ask a question")
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {', '.join(SCOPES)}")
    if not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    base = base or knowledge_dir()
    sources = {s.id: s for s in load_sources(base)}
    not_built = KnowledgeError("The knowledge base has not been built. Run: uv run lottery kb build")
    if not (base / ".index").is_dir():
        raise not_built
    client = _client(base)
    if scope not in {c.name for c in client.list_collections()}:
        raise not_built
    collection = client.get_collection(scope, embedding_function=None)
    stale = collection.metadata.get("fingerprint") != _fingerprint(base, list(sources.values()))
    size = collection.count()
    if not size:
        return SearchResult(query, True, (), stale)

    found = collection.query(query_embeddings=_embedder()([query]), n_results=size,
                             include=["documents", "metadatas", "distances"])
    on = on or date.today()

    def allowed(source: Source | None) -> bool:
        if source is None:
            return False          # removed from the list since the index was built
        if scope == "theory":
            return True
        return (source.game == game and source.effective_from <= on
                and (source.effective_to is None or on <= source.effective_to))

    rows = [(sources[m["source"]], m, text, 1 - distance)
            for m, text, distance in zip(found["metadatas"][0], found["documents"][0], found["distances"][0])
            if allowed(sources.get(m["source"]))]
    if not rows:
        return SearchResult(query, True, (), stale)

    # Combine the two rankings (reciprocal rank fusion). Rows arrive in order of meaning.
    scores = [1 / (60 + rank) for rank in range(len(rows))]
    keyword = bm25(query, [f"{s.title} {m['section']} {text}" for s, m, text, _ in rows])
    by_keyword = sorted((i for i in range(len(rows)) if keyword[i] > 0), key=lambda i: -keyword[i])
    for rank, i in enumerate(by_keyword):
        scores[i] += 1 / (60 + rank)

    passages: list[Passage] = []
    used: Counter[str] = Counter()
    for i in sorted(range(len(rows)), key=lambda i: -scores[i]):
        source, m, text, similarity = rows[i]
        if used[source.id] >= MAX_PER_SOURCE:
            continue
        used[source.id] += 1
        passages.append(Passage(
            source.id, _citation(source, m["section"], m["page"]), source.url, text, round(similarity, 3),
            source.effective_from.isoformat() if source.effective_from else None,
            source.effective_to.isoformat() if source.effective_to else None,
        ))
        if len(passages) == limit:
            break
    return SearchResult(query, rows[0][3] < WEAK_SIMILARITY, tuple(passages), stale)


def search_external(topic: str, base: Path | None = None) -> tuple[ExternalLink, ...]:
    """Curated further reading that shares words with ``topic``, best match first."""
    if not topic.strip():
        raise ValueError("Give a topic")
    path = (base or knowledge_dir()) / "external.toml"
    if not path.is_file():
        raise KnowledgeError(f"No list of external sources at {path}")
    links = [ExternalLink(**raw) for raw in tomllib.loads(path.read_text(encoding="utf-8")).get("links", [])]
    scores = bm25(topic, [f"{x.title} {x.kind} {x.about}" for x in links])
    return tuple(links[i] for i in sorted(range(len(links)), key=lambda i: -scores[i]) if scores[i] > 0)
