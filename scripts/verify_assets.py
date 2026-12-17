"""Verify packaged retrieval assets before release.

Checks: manifest exists, source checksums unchanged, Chroma count == manifest
count, every stored ID has aligned metadata, encoder matches runtime setting.

Usage: python -m scripts.verify_assets [--raw data/raw]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chromadb  # noqa: E402

from app.config import get_settings  # noqa: E402


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    args = ap.parse_args()
    problems = []
    manifest = json.loads(Path(s.manifest_path).read_text())

    for name, digest in manifest["source_checksums"].items():
        p = Path(args.raw) / name
        if not p.exists():
            problems.append(f"missing source {name}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            problems.append(f"checksum changed: {name}")

    col = chromadb.PersistentClient(path=s.chroma_path).get_collection(s.chroma_collection)
    got = col.get(include=["metadatas"])
    if len(got["ids"]) != manifest["chunk_count"]:
        problems.append(f"count {len(got['ids'])} != manifest {manifest['chunk_count']}")
    for cid, md in zip(got["ids"], got["metadatas"]):
        if md.get("chunk_id") != cid:
            problems.append(f"misaligned metadata for {cid}")
    if manifest["embedding_backend"] != s.embedding_backend:
        problems.append(f"encoder mismatch: index={manifest['embedding_backend']} runtime={s.embedding_backend}")

    print(json.dumps({"encoder": manifest["encoder"], "chunks": manifest["chunk_count"],
                      "built_at": manifest["built_at"], "problems": problems}, indent=2))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
