"""Tests for the library, the passages and the search. No test downloads the embedding model."""

import json
from pathlib import Path

import pytest

from ai.canada_style.ask import index
from ai.canada_style.ask.index import Library, LibraryError, Passage

SAVED = json.loads((Path(__file__).parent / "fixtures/ask/vectors.json").read_text(encoding="utf-8"))


def _saved_embedder(texts):
    """Look vectors up in the fixture, so an unsaved text fails instead of loading the model."""
    return [SAVED["vectors"][text] for text in texts]


def test_library_follows_the_rules():
    """30 to 50 documents, and load_sources checks keys, IDs, filters and quote length."""
    sources = index.load_sources()
    assert 30 <= len(sources) <= 50
    assert all(source["url"].startswith("https://") and source["licence"] for source in sources)


def test_passages_match_the_sources():
    """passages.jsonl is what the sources and notes produce today."""
    assert index.read_passages() == index.make_passages(index.load_sources(), index.load_sentences())


def test_only_tylers_notes_are_long():
    """Other people's writing is a short summary. Notes are split at about 150 words."""
    for passage in index.read_passages():
        limit = 150 if passage.url.startswith(index.NOTES_URL) else 130
        assert len(passage.text.split()) <= limit, passage.passage_id


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"quote": "word " * 15}, "longer than 14 words"),
        ({"team": "youth"}, "unknown team"),
        ({"extra": 1}, "wrong keys"),
        ({"summary": 'The coach said "press\n higher" to them.', "quote": "press"}, "not its quote"),
    ],
)
def test_bad_sources_are_rejected(tmp_path, change, message):
    """A long quote, an unknown filter or a stray key stops the build."""
    source = dict.fromkeys(index.SOURCE_KEYS) | {"id": "a", "team": "men", "principle": "press"} | change
    path = tmp_path / "sources.yaml"
    path.write_text(json.dumps({"sources": [source]}))
    with pytest.raises(LibraryError, match=message):
        index.load_sources(path)


NOTE = {"id": "a", "title": "", "publisher": "", "url": "https://example.com", "date": None, "team": "men", "principle": "press"}
SOURCE = NOTE | {"speaker": "A Coach", "licence": "", "quote": "we press", "summary": 'Coach says "we press".\n\nThe men\nrun.'}


@pytest.mark.parametrize(
    ("sentences", "message"),
    [
        ({"a-01": ["The men run."]}, "is not in the passage"),
        ({"a-02": ["The men run fast."]}, "is not in the passage"),
        ({"a-03": ["The men run."]}, "do not exist"),
    ],
)
def test_a_sentence_stands_in_its_passage(sentences, message):
    """Nothing can be shown that a search could not find and Tyler could not read in its place."""
    with pytest.raises(LibraryError, match=message):
        index.make_passages([SOURCE], sentences)


def test_sentences_travel_with_their_passage():
    """Line breaks do not matter, and a quote that the summary uses is not added again."""
    first, second = index.make_passages([SOURCE], {"a-02": ["The men run."]})
    assert (first.text, first.sentences) == ('Coach says "we press".', ())
    assert second.sentences == ("The men run.",)


def test_split_note_keeps_headings():
    """A passage carries every heading above it, and links or empty bullets are left out."""
    note = "# Pressing\n## Triggers\nA pass to the full-back.\nhttps://example.com/video\n- \n## Lines\n" + "word\n" * 200
    passages = index.split_note(note)
    assert passages[0] == ("Pressing > Triggers", "A pass to the full-back.")
    assert [heading for heading, _ in passages[1:]] == ["Pressing > Lines"] * 2


def test_fusion_rewards_agreement():
    """An ID that both searches rank beats one that only one of them ranks first."""
    assert index.fuse([["a", "b", "c"], ["d", "b"]], limit=2) == ["b", "a"]


@pytest.mark.integration
def test_search_with_saved_vectors(tmp_path):
    """Both searches and the filters work on a real index. May install DuckDB's fts extension."""
    library = Library([Passage(**row) for row in SAVED["passages"]], tmp_path / "index.duckdb", _saved_embedder)
    compact, counter_press = list(SAVED["vectors"])[-2:]
    assert library.search(compact)[0].passage_id == "tsn-style-02"
    found = library.search(counter_press)
    assert found[0].passage_id == "fifa-efi-explained-01"
    assert len(found) == 5
    filtered = library.search(compact, team="men", principle="press")
    assert all(passage.team != "women" and passage.principle in ("press", "all") for passage in filtered)


@pytest.mark.integration
def test_index_is_only_rebuilt_when_passages_change(tmp_path):
    """A second build embeds nothing."""
    calls = []

    def embedder(texts):
        calls.append(len(texts))
        return _saved_embedder(texts)

    passages = [Passage(**row) for row in SAVED["passages"]]
    for chosen in (passages, passages, passages[:3]):
        Library(chosen, tmp_path / "index.duckdb", embedder).build()
    assert calls == [7, 3]
