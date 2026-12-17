"""Unit tests for the pieces students implement (M2-M7)."""
import pytest

from app.checks import check_result
from app.context import select_context
from app.errors import ProviderError
from app.indexing import parse_document, split_into_passages
from app.llm import ModelResult, build_messages, parse_model_output
from app.retrieval import Hit, build_where_filter
from tests.conftest import ROOT


def hit(cid, words, version="1.0"):
    return Hit(cid, "x " * words, {"word_count": words, "version": version}, 0.1)


# --- M2 chunking ---
def test_passages_carry_provenance():
    meta, body = parse_document(ROOT / "data/raw/PUB-003_international_transfers.md")
    ps = split_into_passages(meta, body)
    assert [p.chunk_id for p in ps] == ["PUB-003-v1.2-S1", "PUB-003-v1.2-S2", "PUB-003-v1.2-S3"]
    md = ps[0].metadata
    for f in ("document_id", "version", "status", "access_label", "chunk_id", "word_count"):
        assert f in md
    assert "13:00 Riyadh time on a business day" in ps[0].text


# --- M3 eligibility filter ---
def test_where_filter_restricts_labels_and_status():
    f = build_where_filter(["public"])
    assert {"access_label": {"$in": ["public"]}} in f["$and"]
    assert {"status": {"$eq": "current"}} in f["$and"]


# --- M4 budget ---
def test_small_budget_omits_whole_passage():
    hits = [hit("S-04", 85), hit("S-11", 60), hit("S-17", 97)]
    sel, omitted, used = select_context(hits, 80)
    assert [h.chunk_id for h in sel] == ["S-11"] and omitted == ["S-04", "S-17"] and used == 60
    sel, omitted, used = select_context(hits, 250)
    assert len(sel) == 3 and used == 242


# --- M5 prompt + parsing ---
def test_messages_separate_rules_and_evidence():
    msgs = build_messages("When?", [Hit("PUB-1-v1.0-S1", "Open 9-5", {"version": "1.0"}, 0.1)])
    assert msgs[0]["role"] == "system" and "ONLY" in msgs[0]["content"]
    assert "[PUB-1-v1.0-S1 | version 1.0]" in msgs[1]["content"]


@pytest.mark.parametrize("raw", ["not json", '{"status":"maybe"}', '["a"]', '{"status":"answered","citations":"x"}'])
def test_malformed_output_is_provider_error(raw):
    with pytest.raises(ProviderError):
        parse_model_output(raw, "m")


def test_fenced_json_is_accepted():
    r = parse_model_output('```json\n{"status":"answered","answer":"Yes","citations":["A"]}\n```', "m")
    assert r.status == "answered" and r.citations == ["A"]


# --- M6 output checks ---
def test_citation_must_be_in_selected_context():
    with pytest.raises(ProviderError):
        check_result(ModelResult("answered", "Open 9-5", ["S-99"], "m"), ["S-17"])


def test_blank_answer_is_provider_error():
    with pytest.raises(ProviderError):
        check_result(ModelResult("answered", "  ", ["S-17"], "m"), ["S-17"])


def test_no_answer_clears_citations():
    r = check_result(ModelResult("insufficient_evidence", "guess", ["S-17"], "m"), ["S-17"])
    assert r.answer == "" and r.citations == []
