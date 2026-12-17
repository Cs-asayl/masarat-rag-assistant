"""Eligible-evidence retrieval from ChromaDB.

Eligibility (access label + current status) is applied INSIDE the vector
query, so ineligible passages never enter the ranked candidate set.
"""
import json
from dataclasses import dataclass
from pathlib import Path

import chromadb

from app.config import Settings
from app.embeddings import ENCODER_NAMES, get_embedding_function
from app.errors import ConfigurationError


@dataclass
class Hit:
    chunk_id: str
    text: str
    metadata: dict
    distance: float

    @property
    def word_count(self) -> int:
        return int(self.metadata.get("word_count", len(self.text.split())))


def build_where_filter(allowed_labels: list[str]) -> dict:
    """Return a Chroma `where` filter that keeps only eligible passages:
    access_label in allowed_labels AND status == "current".
    """
    # >>> SOLUTION M3: return a Chroma filter using "$and", "$in" and "$eq".
    return {"$and": [
        {"access_label": {"$in": allowed_labels}},
        {"status": {"$eq": "current"}},
    ]}
    # <<< SOLUTION


class Retriever:
    def __init__(self, settings: Settings):
        self.settings = settings
        manifest_path = Path(settings.manifest_path)
        if not manifest_path.exists():
            raise ConfigurationError("index manifest missing")
        self.manifest = json.loads(manifest_path.read_text())
        # Encoder compatibility: query encoder must match the index encoder.
        if self.manifest["embedding_backend"] != settings.embedding_backend:
            raise ConfigurationError(
                f"encoder mismatch: index={self.manifest['embedding_backend']} "
                f"runtime={settings.embedding_backend}")
        client = chromadb.PersistentClient(path=settings.chroma_path)
        self.collection = client.get_collection(
            name=settings.chroma_collection,
            embedding_function=get_embedding_function(settings.embedding_backend),
        )
        if self.collection.count() != self.manifest["chunk_count"]:
            raise ConfigurationError("index count does not match manifest")
        self.encoder = ENCODER_NAMES[settings.embedding_backend]

    def search(self, question: str, allowed_labels: list[str]) -> list[Hit]:
        if not allowed_labels:
            return []
        res = self.collection.query(
            query_texts=[question],
            n_results=self.settings.top_k,
            where=build_where_filter(allowed_labels),
            include=["documents", "metadatas", "distances"],
        )
        return [
            Hit(chunk_id=i, text=d, metadata=m, distance=float(dist))
            for i, d, m, dist in zip(res["ids"][0], res["documents"][0],
                                     res["metadatas"][0], res["distances"][0])
        ]
