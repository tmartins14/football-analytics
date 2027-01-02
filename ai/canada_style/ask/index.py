"""index — turns the library into passages, and searches them.

`sources.yaml`, `sentences.yaml` and `voices.yaml` become `passages.jsonl` (in git). That becomes `index.duckdb` (not in
git), which holds one embedding per passage and DuckDB's keyword index. The first
build downloads the embedding model and DuckDB's `fts` extension, once.

Usage:
    python -m ai.canada_style.ask.index                          # rebuild both files
    python -m ai.canada_style.ask.index "What is a mid-block?"   # show the top five
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from pathlib import Path

import duckdb
import yaml

from ai.canada_style.fetch import write_atomic

ASK_DIR = Path(__file__).resolve().parent
REPO_DIR = ASK_DIR.parents[2]
SOURCES_PATH = ASK_DIR / "library" / "sources.yaml"
SENTENCES_PATH = ASK_DIR / "library" / "sentences.yaml"
VOICES_PATH = ASK_DIR / "library" / "voices.yaml"
PASSAGES_PATH = ASK_DIR / "library" / "passages.jsonl"
INDEX_PATH = ASK_DIR / "library" / "index.duckdb"

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
PASSAGE_WORDS = 150
MAX_QUOTE_WORDS = 14
TOP_K = 5
# How many results each search hands to the fusion, and its usual constant.
CANDIDATES = 20
FUSION_K = 60
# What a passage's score is multiplied by when it only offers what a journalist, an analyst or an opponent says. Tyler
# wants Canada's own voices to weigh more. Only these passages are held back, so definitions and notes keep their place
# beside Canada's voices. At 0.95, one that both searches put first scores as if both had put it fourth: a few
# passages that match nearly as well can pass it, and it will usually still make the top five. Chosen from that sum, not
# from search results.
WRITER_WEIGHT = 0.95

# A link to a file in this repo marks a source as one of Tyler's own notes.
NOTES_URL = "https://github.com/tmartins14/football-analytics/blob/main/"
SOURCE_KEYS = {
    "id", "title", "publisher", "url", "date", "team", "principle", "speaker", "licence", "summary", "quote",
}  # fmt: skip
TEAMS = ("men", "women", "both")
# "all" matches every filter. "context" is background, found only without a filter.
PRINCIPLES = ("press", "attack_quickly", "compact", "all", "context")
# Whose voice a sentence carries. voices.yaml says what each one means.
VOICES = ("canada", "definition", "writer", "opponent", "report", "notes")
# Someone's view of Canada from outside.
OUTSIDE_VIEWS = frozenset({"writer", "opponent"})

Embedder = Callable[[Sequence[str]], list[list[float]]]


class LibraryError(RuntimeError):
    """A library entry breaks the rules, or the index can't be built."""


@dataclass(frozen=True)
class Passage:
    """One searchable piece of a source."""

    passage_id: str
    source_id: str
    title: str
    heading: str
    text: str
    url: str
    publisher: str
    date: str | None
    team: str
    principle: str
    speaker: str | None
    # The sentences an answer may show, word for word from the text. Empty for a passage that is only searchable.
    sentences: tuple[str, ...] = ()
    # Whose voice each of those sentences carries, in the same order.
    voices: tuple[str, ...] = ()


def load_sources(path: Path = SOURCES_PATH) -> list[dict]:
    """Read sources.yaml and check every entry.

    Args:
        path: The YAML file.

    Returns:
        The entries, in order.

    Raises:
        LibraryError: An entry has wrong keys, a repeated ID, an unknown team
            or principle, a quote of 15 words or more, or quoted words in the
            summary that are not its quote.
    """
    sources = yaml.safe_load(path.read_text(encoding="utf-8"))["sources"]
    seen = set()
    for source in sources:
        name = source.get("id")
        if set(source) != SOURCE_KEYS:
            raise LibraryError(f"{name}: wrong keys {sorted(set(source) ^ SOURCE_KEYS)}")
        if name in seen:
            raise LibraryError(f"{name}: the ID is used twice")
        seen.add(name)
        if source["team"] not in TEAMS or source["principle"] not in PRINCIPLES:
            raise LibraryError(f"{name}: unknown team or principle")
        if source["quote"] and len(source["quote"].split()) > MAX_QUOTE_WORDS:
            raise LibraryError(f"{name}: the quote is longer than {MAX_QUOTE_WORDS} words")
        quoted = re.findall(r'"([^"]+)"', " ".join((source["summary"] or "").split()))
        if any(words.strip(" .,") != (source["quote"] or "").strip(" .,") for words in quoted):
            raise LibraryError(f"{name}: the summary quotes words that are not its quote")
    return sources


def split_note(markdown: str) -> list[tuple[str, str]]:
    """Split a note into passages of about 150 words that keep their heading.

    Args:
        markdown: The note's content.

    Returns:
        (heading, text) for each passage. A heading includes the ones above it.
    """
    passages: list[tuple[str, str]] = []
    headings: list[tuple[int, str]] = []
    lines: list[str] = []

    def flush() -> None:
        if lines:
            passages.append((" > ".join(title for _, title in headings), "\n".join(lines)))
            lines.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if match := re.match(r"(#+)\s+(.+)", line):
            flush()
            level = len(match[1])
            headings = [item for item in headings if item[0] < level] + [(level, match[2].strip("* "))]
        elif re.search(r"[A-Za-z]{2}", line) and not re.fullmatch(r"https?://\S+", line):
            if lines and sum(len(item.split()) for item in lines) + len(line.split()) > PASSAGE_WORDS:
                flush()
            lines.append(line)
    flush()
    return passages


def split_summary(source: dict) -> list[tuple[str, str]]:
    """Make one passage per paragraph of a summary, with the quote where its speaker is named, unless it is already used.

    Args:
        source: An entry of sources.yaml.

    Returns:
        (heading, text) for each passage.
    """
    texts = [" ".join(paragraph.split()) for paragraph in re.split(r"\n\s*\n", source["summary"].strip())]
    if source["quote"]:
        surname = (source["speaker"] or "").split(" ")[-1]
        place = next((index for index, text in enumerate(texts) if surname in text), 0)
        if not any(source["quote"].strip(" .,") in text for text in texts):
            texts[place] += f' {source["speaker"]}: "{source["quote"]}"'
    return [("", text) for text in texts]


def load_sentences(path: Path = SENTENCES_PATH) -> dict[str, list[str]]:
    """Read sentences.yaml.

    Args:
        path: The YAML file.

    Returns:
        The sentences an answer may show, by passage ID.
    """
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def make_passages(sources: list[dict], sentences: dict[str, list[str]], repo_dir: Path = REPO_DIR) -> list[Passage]:
    """Turn sources into passages.

    Args:
        sources: Result of load_sources.
        sentences: Result of load_sentences.
        repo_dir: Where Tyler's notes are read from.

    Returns:
        Every passage, numbered within its source.

    Raises:
        LibraryError: A sentence does not stand in its passage word for word,
            or its passage does not exist.
    """
    passages = []
    for source in sources:
        if source["url"].startswith(NOTES_URL):
            note = repo_dir / source["url"].removeprefix(NOTES_URL)
            parts = split_note(note.read_text(encoding="utf-8"))
        else:
            parts = split_summary(source)
        published = source["date"]
        passages.extend(
            Passage(
                passage_id=f"{source['id']}-{number:02d}",
                source_id=source["id"],
                title=source["title"],
                heading=heading,
                text=text,
                url=source["url"],
                publisher=source["publisher"],
                date=published.isoformat() if isinstance(published, date) else published,
                team=source["team"],
                principle=source["principle"],
                speaker=source["speaker"],
                sentences=tuple(sentences.get(f"{source['id']}-{number:02d}", ())),
            )
            for number, (heading, text) in enumerate(parts, 1)
        )
    if unknown := set(sentences) - {item.passage_id for item in passages}:
        raise LibraryError(f"sentences.yaml names passages that do not exist: {', '.join(sorted(unknown))}")
    for item in passages:
        text = " ".join(item.text.split())
        for sentence in item.sentences:
            if sentence not in text:
                raise LibraryError(f'{item.passage_id}: "{sentence}" is not in the passage')
    return passages


def load_voices(path: Path = VOICES_PATH) -> dict[str, list[str]]:
    """Read voices.yaml.

    Args:
        path: The YAML file.

    Returns:
        The voice of each sentence in sentences.yaml, by passage ID.
    """
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def add_voices(passages: list[Passage], voices: dict[str, list[str]]) -> list[Passage]:
    """Give every sentence its voice.

    Args:
        passages: Result of make_passages.
        voices: Result of load_voices.

    Returns:
        The same passages, with voices.

    Raises:
        LibraryError: A sentence has no voice, a voice has no sentence, or a
            voice is unknown.
    """
    if unknown := set(voices) - {item.passage_id for item in passages}:
        raise LibraryError(f"voices.yaml names passages that do not exist: {', '.join(sorted(unknown))}")
    for item in passages:
        found = voices.get(item.passage_id, [])
        if len(found) != len(item.sentences):
            raise LibraryError(f"{item.passage_id}: {len(item.sentences)} sentences and {len(found)} voices")
        if wrong := set(found) - set(VOICES):
            raise LibraryError(f"{item.passage_id}: unknown voice {', '.join(sorted(wrong))}")
    return [replace(item, voices=tuple(voices.get(item.passage_id, ()))) for item in passages]


def search_weight(passage: Passage) -> float:
    """Say how much a passage counts in a search.

    Args:
        passage: A passage from the library.

    Returns:
        WRITER_WEIGHT if it offers nothing but views from outside Canada's teams, and 1 for every other passage.
    """
    return WRITER_WEIGHT if passage.voices and OUTSIDE_VIEWS.issuperset(passage.voices) else 1.0


def write_passages(passages: list[Passage], path: Path = PASSAGES_PATH) -> None:
    """Write passages.jsonl.

    Args:
        passages: Result of make_passages.
        path: File to write.
    """
    write_atomic(path, "".join(json.dumps(vars(item), ensure_ascii=False) + "\n" for item in passages).encode())


def read_passages(path: Path = PASSAGES_PATH) -> list[Passage]:
    """Read passages.jsonl.

    Args:
        path: File to read.

    Returns:
        Every passage.
    """
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    return [Passage(**row | {key: tuple(row[key]) for key in ("sentences", "voices")}) for row in rows]


@cache
def _load_model():  # noqa: ANN202 - fastembed is only imported when a search needs it
    """Load the embedding model, downloading it on first use."""
    from fastembed import TextEmbedding

    return TextEmbedding(EMBEDDING_MODEL)


def embed(texts: Sequence[str]) -> list[list[float]]:
    """Embed texts with the local model.

    Args:
        texts: Passages or questions.

    Returns:
        One vector per text.
    """
    return [vector.tolist() for vector in _load_model().embed(list(texts))]


def _searchable(passage: Passage) -> str:
    """Return the text that both searches see."""
    return "\n".join(part for part in (passage.title, passage.heading, passage.text) if part)


def _fingerprint(passages: list[Passage]) -> str:
    """Hash what the index was built from."""
    content = json.dumps([EMBEDDING_MODEL, [vars(item) for item in passages]], sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()


def fuse(rankings: Sequence[Sequence[str]], limit: int = TOP_K, weights: Mapping[str, float] | None = None) -> list[str]:
    """Combine rankings with reciprocal rank fusion.

    Args:
        rankings: Lists of IDs, best first.
        limit: How many IDs to return.
        weights: What to multiply an ID's sum by. 1 for an ID that is not in it.

    Returns:
        The IDs with the highest sum of 1 / (60 + rank), times their weight. Ties go in ID order.
    """
    weights = weights or {}
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0) + weights.get(item, 1) / (FUSION_K + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))[:limit]


class Library:
    """The searchable passages."""

    def __init__(self, passages: list[Passage], path: Path = INDEX_PATH, embedder: Embedder = embed) -> None:
        self.passages = {item.passage_id: item for item in passages}
        self.path = path
        self.embedder = embedder

    def build(self) -> None:
        """Build the index file, unless it already matches the passages.

        Raises:
            LibraryError: DuckDB's keyword search extension can't be installed.
        """
        passages = list(self.passages.values())
        fingerprint = _fingerprint(passages)
        if self.path.exists():
            with duckdb.connect(str(self.path), read_only=True) as connection:
                if connection.execute("select fingerprint from built_from").fetchone() == (fingerprint,):
                    return
        vectors = self.embedder([_searchable(item) for item in passages])
        partial = self.path.with_suffix(".partial.duckdb")
        partial.unlink(missing_ok=True)
        with duckdb.connect(str(partial)) as connection:
            connection.execute(
                "create table passages (passage_id varchar, team varchar, principle varchar, "
                f"content varchar, embedding float[{DIMENSIONS}])"
            )
            connection.executemany(
                "insert into passages values (?, ?, ?, ?, ?)",
                [
                    (item.passage_id, item.team, item.principle, _searchable(item), vector)
                    for item, vector in zip(passages, vectors, strict=True)
                ],
            )
            _load_fts(connection)
            connection.execute("pragma create_fts_index('passages', 'passage_id', 'content')")
            connection.execute("create table built_from as select ? as fingerprint", [fingerprint])
        partial.replace(self.path)

    def search(self, query: str, team: str | None = None, principle: str | None = None) -> list[Passage]:
        """Find the five passages that best match a question.

        Args:
            query: What to look for.
            team: "men" or "women". Passages about both teams always count.
            principle: "press", "attack_quickly" or "compact". Passages about
                the whole style always count.

        Returns:
            Up to five passages, best first.
        """
        self.build()
        allowed = "($team is null or team in ($team, 'both')) and ($principle is null or principle in ($principle, 'all'))"
        filters = {"team": team, "principle": principle, "candidates": CANDIDATES}
        with duckdb.connect(str(self.path), read_only=True) as connection:
            _load_fts(connection)
            by_meaning = connection.execute(
                f"""
                select passage_id from passages where {allowed}
                order by array_cosine_similarity(embedding, $vector::float[{DIMENSIONS}]) desc, passage_id
                limit $candidates
                """,
                {**filters, "vector": self.embedder([query])[0]},
            ).fetchall()
            by_keyword = connection.execute(
                f"""
                select passage_id
                from (select *, fts_main_passages.match_bm25(passage_id, $query) as score from passages)
                where score is not null and {allowed}
                order by score desc, passage_id
                limit $candidates
                """,
                {**filters, "query": query},
            ).fetchall()
        weights = {key: search_weight(item) for key, item in self.passages.items()}
        found = fuse([[row[0] for row in by_meaning], [row[0] for row in by_keyword]], weights=weights)
        return [self.passages[passage_id] for passage_id in found]


def _load_fts(connection: duckdb.DuckDBPyConnection) -> None:
    """Load DuckDB's keyword search extension, installing it on first use."""
    try:
        connection.execute("load fts")
    except duckdb.IOException:
        try:
            connection.execute("install fts")
            connection.execute("load fts")
        except duckdb.Error as error:
            raise LibraryError(f"DuckDB's fts extension could not be installed: {error}") from error


def main() -> int:
    """Rebuild the passages and the index, and run one search if asked.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="?", help="a question to search for")
    query = parser.parse_args().query
    try:
        sources = load_sources()
        passages = add_voices(make_passages(sources, load_sentences()), load_voices())
        write_passages(passages)
        library = Library(passages)
        library.build()
    except LibraryError as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    print(f"{len(sources)} sources, {len(passages)} passages")
    for passage in library.search(query) if query else []:
        print(f"{passage.passage_id}  {passage.title}\n    {passage.text[:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
