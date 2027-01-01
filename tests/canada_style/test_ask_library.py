"""Tests for the library, the passages and the search. No test downloads the embedding model."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ai.canada_style.ask import index
from ai.canada_style.ask.index import WRITER_WEIGHT, Library, LibraryError, Passage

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
    passages = index.make_passages(index.load_sources(), index.load_sentences())
    assert index.read_passages() == index.add_voices(passages, index.load_voices())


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


@pytest.mark.parametrize(
    ("voices", "message"),
    [
        ({}, "1 sentences and 0 voices"),
        ({"a-02": ["canada", "writer"]}, "1 sentences and 2 voices"),
        ({"a-02": ["coach"]}, "unknown voice coach"),
        ({"a-01": ["canada"], "a-02": ["canada"]}, "0 sentences and 1 voices"),
        ({"a-03": ["canada"]}, "do not exist"),
    ],
)
def test_every_sentence_needs_one_known_voice(voices, message):
    """A sentence added without a voice stops the build."""
    with pytest.raises(LibraryError, match=message):
        index.add_voices(index.make_passages([SOURCE], {"a-02": ["The men run."]}), voices)


def test_voices_follow_the_sentence():
    """A match report can quote a coach, and an opposing coach is not one of Canada's voices."""
    voices = {text: voice for item in index.read_passages() for text, voice in zip(item.sentences, item.voices, strict=True)}
    assert len(voices) == 134

    def voice(start):
        [found] = {voice for text, voice in voices.items() if text.startswith(start)}
        return found

    assert voice("Morocco's coach, Mohamed Ouahbi") == "opponent"
    assert voice("After the win over the United States in March 2025, assistant coach Mauro Biello") == "canada"
    assert voice("In April 2025 Casey Stoney asked") == "canada"
    assert voice("Bev Priestman said") == "canada"
    assert voice("FIFA's experts wrote") == voice("FIFA's analysts wrote") == "writer"
    assert voice("In a mid-press, FIFA's experts write") == "definition"
    assert voice("Concacaf reported") == "report"
    for text, found in voices.items():
        # Wording that the library only uses for a journalist's or an analyst's own view, and for a definition.
        if any(words in text[:55] for words in (" wrote that", " wrote in ", " wrote after", "Sports Illustrated saw")):
            assert found == "writer", text
        if text.startswith(("FIFA ", "In FIFA's", "By FIFA's", "The FA ")):
            assert found == "definition", text


def test_split_note_keeps_headings():
    """A passage carries every heading above it, and links or empty bullets are left out."""
    note = "# Pressing\n## Triggers\nA pass to the full-back.\nhttps://example.com/video\n- \n## Lines\n" + "word\n" * 200
    passages = index.split_note(note)
    assert passages[0] == ("Pressing > Triggers", "A pass to the full-back.")
    assert [heading for heading, _ in passages[1:]] == ["Pressing > Lines"] * 2


def test_fusion_rewards_agreement():
    """An ID that both searches rank beats one that only one of them ranks first."""
    assert index.fuse([["a", "b", "c"], ["d", "b"]], limit=2) == ["b", "a"]


def test_a_writers_passage_is_held_back_a_little():
    """First in both searches counts like fourth, so close matches pass it and weak ones don't."""
    order = list("abcdefgh")
    assert index.fuse([order, order], weights={"a": WRITER_WEIGHT}) == list("bcdae")
    assert index.fuse([order, order], weights={}) == index.fuse([order, order]) == list("abcde")


@pytest.mark.parametrize(
    ("voices", "weight"),
    [
        (("writer",), WRITER_WEIGHT),
        (("opponent", "writer"), WRITER_WEIGHT),
        (("writer", "canada"), 1),
        (("writer", "definition"), 1),
        (("canada",), 1),
        (("definition",), 1),
        (("notes",), 1),
        (("report",), 1),
        ((), 1),
    ],
)
def test_only_passages_with_nothing_but_outside_views_are_held_back(voices, weight):
    """Definitions and notes keep their place, and so does a note that is only there to be found."""
    [passage] = index.make_passages([SOURCE | {"summary": "The men run."}], {})
    assert index.search_weight(replace(passage, voices=voices)) == weight
    assert 0.9 <= WRITER_WEIGHT < 1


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
def test_search_uses_the_weight(tmp_path):
    """The same passages come back in another order when the best match is only a writer's view."""
    passages = [Passage(**row) for row in SAVED["passages"]]
    compact = list(SAVED["vectors"])[-2]

    def found(voices):
        voiced = [replace(item, voices=voices.get(item.passage_id, ("canada",))) for item in passages]
        library = Library(voiced, tmp_path / f"{len(voices)}.duckdb", _saved_embedder)
        return [item.passage_id for item in library.search(compact)]

    plain = found({})
    weighted = found({plain[0]: ("writer",)})
    assert plain[0] == "tsn-style-02"
    assert weighted[0] == plain[1] and plain[0] in weighted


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
