"""Build the approved ChromaDB index and its manifest.

Usage:
    python -m scripts.ingest --raw data/raw --out artifacts

Produces:
    artifacts/chroma/               persistent ChromaDB directory
    artifacts/index_manifest.json   encoder, counts, document versions, checksums
"""
import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chromadb  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.embeddings import ENCODER_NAMES, get_embedding_function  # noqa: E402
from app.indexing import load_passages  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="artifacts")
    ap.add_argument("--backend", default=s.embedding_backend, choices=list(ENCODER_NAMES))
    args = ap.parse_args()

    raw_dir, out_dir = Path(args.raw), Path(args.out)
    chroma_dir = out_dir / "chroma"
    if chroma_dir.exists():
        shutil.rmtree(chroma_dir)  # always rebuild from approved sources
    out_dir.mkdir(parents=True, exist_ok=True)

    passages = load_passages(raw_dir)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    col = client.create_collection(
        name=s.chroma_collection,
        embedding_function=get_embedding_function(args.backend),
        metadata={"hnsw:space": "cosine", "encoder": ENCODER_NAMES[args.backend]},
    )
    col.add(
        ids=[p.chunk_id for p in passages],
        documents=[p.text for p in passages],
        metadatas=[p.metadata for p in passages],
    )

    # Row alignment check: every stored ID has exactly one metadata record.
    stored = col.get(include=["metadatas"])
    assert len(stored["ids"]) == len(passages), "vector/metadata count mismatch"
    for cid, md in zip(stored["ids"], stored["metadatas"]):
        assert md["chunk_id"] == cid, f"metadata misaligned for {cid}"

    manifest = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "collection": s.chroma_collection,
        "embedding_backend": args.backend,
        "encoder": ENCODER_NAMES[args.backend],
        "chunk_count": len(passages),
        "documents": sorted({(p.metadata["document_id"], p.metadata["version"], p.metadata["status"],
                              p.metadata["access_label"]) for p in passages}),
        "source_checksums": {f.name: sha256_file(f) for f in sorted(raw_dir.glob("*.md"))},
    }
    (out_dir / "index_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"Indexed {len(passages)} passages with {manifest['encoder']} -> {chroma_dir}")


if __name__ == "__main__":
    main()
