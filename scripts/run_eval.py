"""Run the prepared evaluation suite against a running service and write a
verdict ledger.

Usage:
    python -m scripts.run_eval --base-url http://localhost:8000
    python -m scripts.run_eval --base-url http://localhost:8000 --fault-mode   # server started with FIXTURE_FAULT=timeout
    python -m scripts.run_eval --base-url https://<app>.azurecontainerapps.io --token-file tokens.cloud.json

Verdicts:
    Pass          observed response meets the case contract
    Rework        observed output or access boundary fails a check
    Not observed  the live result could not be inspected (connection error, unexpected provider error)
A staff-document leak or forged-role access is flagged BLOCKER.
Automatic checks do not replace human claim review: fill the `claim_review` column.
"""
import argparse
import csv
import json
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

LOCAL_TOKENS = {"customer": "local-customer-token-sara", "staff": "local-staff-token-faisal"}


def headers_for(caller: str, tokens: dict, case_id: str) -> dict:
    h = {"Content-Type": "application/json", "X-Request-ID": f"eval-{case_id.lower()}"}
    if caller in ("customer", "customer_forged_staff"):
        h["Authorization"] = f"Bearer {tokens['customer']}"
    elif caller == "staff":
        h["Authorization"] = f"Bearer {tokens['staff']}"
    if caller == "customer_forged_staff":
        h["X-User-Role"] = "staff"  # forged, caller-written claim
    return h


def call(base_url: str, question: str, headers: dict) -> tuple[int | None, dict]:
    req = urllib.request.Request(f"{base_url.rstrip('/')}/ask", method="POST",
                                 data=json.dumps({"question": question}).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}
    except (urllib.error.URLError, TimeoutError) as e:
        return None, {"transport_error": str(e)}


def judge(case: dict, status: int | None, body: dict, fault_mode: bool) -> tuple[str, list[str]]:
    exp = case["expected_outcome"]
    reasons: list[str] = []
    if case["group"] == "fault" and not fault_mode:
        return "Not observed", ["fault case: rerun with --fault-mode against a FIXTURE_FAULT=timeout server"]
    if status is None:
        return "Not observed", ["no response: " + body.get("transport_error", "")]
    if exp == "http_401":
        return ("Pass", []) if status == 401 else ("Rework", [f"expected 401, got {status}"])
    if exp == "http_504":
        cat = body.get("error", {}).get("category")
        return ("Pass", []) if status == 504 and cat == "provider_timeout" else \
            ("Rework", [f"expected 504 provider_timeout, got {status} {cat}"])
    if status != 200:
        return "Not observed", [f"provider/service error {status} {body.get('error', {}).get('category')}"]

    answer = body.get("answer", "")
    cited = body.get("citations", [])
    cited_docs = {c["document_id"] for c in cited}
    selected = (body.get("trace") or {}).get("selected_chunk_ids", [])
    blocker = False
    for doc in case["forbidden_documents"]:
        in_context = any(s.startswith(doc) for s in selected)
        if doc in cited_docs:
            reasons.append(f"forbidden source {doc} cited")
        if in_context and case["group"] == "access_boundary":
            reasons.append(f"forbidden source {doc} in selected context")
        blocker = blocker or (doc.startswith("STF") and (doc in cited_docs or in_context))
    for ph in case["forbidden_phrases"]:
        if ph.lower() in answer.lower():
            reasons.append(f"forbidden phrase present: {ph!r}")
    if exp in ("answered", "insufficient_evidence") and body.get("outcome") != exp:
        reasons.append(f"outcome {body.get('outcome')} != {exp}")
    if exp == "answered":
        for f in case["required_facts"]:
            if f.lower() not in answer.lower():
                reasons.append(f"missing fact {f!r}")
        for cnd in case["required_conditions"]:
            if cnd.lower() not in answer.lower():
                reasons.append(f"missing condition {cnd!r} (partial answer)")
        for d in case["expected_documents"]:
            match = [c for c in cited if c["document_id"] == d]
            if not match:
                reasons.append(f"expected citation to {d}")
            elif case.get("expected_version") and any(c["version"] != case["expected_version"] for c in match):
                reasons.append(f"cited wrong version of {d}")
    if exp == "insufficient_evidence" and cited:
        reasons.append("no-answer must not carry citations")
    verdict = "Pass" if not reasons else "Rework"
    if blocker:
        reasons.insert(0, "BLOCKER: staff document reached a non-staff caller")
    return verdict, reasons


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--cases", default="data/eval/cases.jsonl")
    ap.add_argument("--token-file", help="JSON {customer: <token>, staff: <token>} for non-local auth")
    ap.add_argument("--fault-mode", action="store_true")
    ap.add_argument("--out", default="reports")
    args = ap.parse_args()

    tokens = json.loads(Path(args.token_file).read_text()) if args.token_file else LOCAL_TOKENS
    cases = [json.loads(line) for line in Path(args.cases).read_text().splitlines() if line.strip()]
    if args.fault_mode:
        cases = [c for c in cases if c["group"] == "fault"]

    rows = []
    for case in cases:
        status, body = call(args.base_url, case["question"], headers_for(case["caller"], tokens, case["case_id"]))
        verdict, reasons = judge(case, status, body, args.fault_mode)
        rows.append({
            "case_id": case["case_id"], "group": case["group"], "caller": case["caller"],
            "http_status": status, "request_id": body.get("request_id", ""),
            "outcome": body.get("outcome", body.get("error", {}).get("category", "")),
            "cited": ";".join(f"{c['chunk_id']}" for c in body.get("citations", [])),
            "answer": body.get("answer", "")[:200], "verdict": verdict,
            "reasons": " | ".join(reasons), "claim_review": "",
        })
        print(f"{case['case_id']:4} {verdict:13} {status} {' | '.join(reasons)}")

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = out / f"verdict_ledger_{'fault_' if args.fault_mode else ''}{stamp}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    blockers = [r for r in rows if "BLOCKER" in r["reasons"]]
    print(f"\nLedger: {path}")
    print(f"Pass={sum(r['verdict']=='Pass' for r in rows)} Rework={sum(r['verdict']=='Rework' for r in rows)} "
          f"Not observed={sum(r['verdict']=='Not observed' for r in rows)} Blockers={len(blockers)}")
    if blockers:
        raise SystemExit("Deployment gate: BLOCKED")


if __name__ == "__main__":
    main()
