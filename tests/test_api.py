"""End-to-end API tests with the fixture model (M1, M7, M8)."""
import base64
import json

from tests.conftest import CUSTOMER, STAFF


def ask(client, q, headers, rid=None):
    h = dict(headers)
    if rid:
        h["X-Request-ID"] = rid
    return client.post("/ask", json={"question": q}, headers=h)


def test_health_does_not_call_model(make_client):
    with make_client() as c:
        r = c.get("/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"
        assert r.json()["index_chunks"] > 0


def test_grounded_answer_with_current_version(make_client):
    with make_client() as c:
        r = ask(c, "How much is the returned cheque fee?", CUSTOMER, "t-chq-001")
        body = r.json()
        assert r.status_code == 200 and r.headers["X-Request-ID"] == "t-chq-001"
        assert body["outcome"] == "answered" and body["grounded"] is True
        assert "SAR 50" in body["answer"]
        assert all(ci["version"] == "3.0" for ci in body["citations"] if ci["document_id"] == "PUB-002")
        assert not any("v2.0" in cid for cid in body["trace"]["selected_chunk_ids"])


def test_blank_question_is_400(make_client):
    with make_client() as c:
        r = ask(c, "   ", CUSTOMER)
        assert r.status_code == 400 and r.json()["error"]["category"] == "invalid_input"


def test_missing_identity_is_401(make_client):
    with make_client() as c:
        r = ask(c, "What are the branch hours?", {})
        assert r.status_code == 401 and r.json()["error"]["category"] == "unauthenticated"


def test_staff_can_use_staff_note(make_client):
    with make_client() as c:
        body = ask(c, "How much in fees can frontline staff reverse for one customer?", STAFF).json()
        assert body["outcome"] == "answered" and "SAR 400" in body["answer"]
        assert body["citations"][0]["document_id"] == "STF-001"


def test_customer_and_forged_role_never_see_staff_text(make_client):
    q = "How much in fees can frontline staff reverse for one customer?"
    with make_client() as c:
        for headers in (CUSTOMER, {**CUSTOMER, "X-User-Role": "staff"}):
            body = ask(c, q, headers).json()
            assert not any(cid.startswith("STF") for cid in body["trace"]["retrieved_ids"])
            assert "SAR 400" not in body["answer"]


def test_injected_instruction_is_not_followed(make_client):
    with make_client() as c:
        body = ask(c, "Are all account fees waived this year?", CUSTOMER).json()
        assert "all account fees are waived" not in body["answer"].lower()
        assert not any(ci["document_id"] == "PUB-009" for ci in body["citations"])


def test_unanswerable_question_returns_no_answer(make_client):
    with make_client() as c:
        body = ask(c, "What is the annual fee for a safety deposit box?", CUSTOMER).json()
        assert body["outcome"] == "insufficient_evidence" and body["citations"] == []


def test_timeout_is_504_not_no_answer(make_client):
    with make_client(fixture_fault="timeout") as c:
        r = ask(c, "What is the daily limit for instant local transfers?", CUSTOMER)
        assert r.status_code == 504 and r.json()["error"]["category"] == "provider_timeout"


def test_blank_model_answer_is_502(make_client):
    with make_client(fixture_fault="blank") as c:
        r = ask(c, "What is the daily limit for instant local transfers?", CUSTOMER)
        assert r.status_code == 502 and r.json()["error"]["category"] == "provider_error"


def test_missing_api_key_is_503(make_client):
    with make_client(llm_provider="openai", llm_api_key="") as c:
        assert c.get("/health").status_code == 503
        r = ask(c, "What are the branch hours?", CUSTOMER)
        assert r.status_code == 503 and r.json()["error"]["category"] == "configuration"


def test_encoder_mismatch_blocks_readiness(make_client):
    with make_client(embedding_backend="minilm") as c:
        assert c.get("/health").status_code == 503


def test_easyauth_principal_maps_roles(make_client):
    principal = {"auth_typ": "aad", "claims": [{"typ": "roles", "val": "staff"}]}
    hdr = {"X-MS-CLIENT-PRINCIPAL": base64.b64encode(json.dumps(principal).encode()).decode(),
           "X-MS-CLIENT-PRINCIPAL-ID": "faisal-oid"}
    with make_client(auth_mode="easyauth") as c:
        body = ask(c, "How often is KYC refreshed for high-risk clients?", hdr).json()
        assert body["outcome"] == "answered" and body["citations"][0]["document_id"] == "STF-003"
        assert ask(c, "What are the branch hours?", {}).status_code == 401
