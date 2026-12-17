"""Pinned encoder selection.

The SAME backend must be used to build the index and to embed questions.
The backend name is written into the index manifest and checked at startup.
"""
import hashlib
import math
import re

from chromadb import Documents, EmbeddingFunction, Embeddings

STOPWORDS = set(
    "a an the is are was be to of in on at for and or by with from as it this that what how much "
    "can do does i my you your we our will when which who per each any".split())

ENCODER_NAMES = {
    "minilm": "chroma-onnx/all-MiniLM-L6-v2",
    "hash": "hash-bow-256 (offline test encoder)",
}


class HashEmbedding(EmbeddingFunction):
    """Deterministic bag-of-words hashing encoder.

    Used only for offline tests and CI where the MiniLM model cannot be
    downloaded. Not suitable for real retrieval quality.
    """

    DIM = 256

    def __init__(self) -> None:  # chroma expects an explicit __init__
        pass

    def __call__(self, input: Documents) -> Embeddings:
        out = []
        for text in input:
            vec = [0.0] * self.DIM
            for tok in re.findall(r"[a-z0-9$%]+(?:[.:][0-9]+)*", text.lower()):
                if tok in STOPWORDS:
                    continue
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                vec[h % self.DIM] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out

    @staticmethod
    def name() -> str:
        return "hash-bow-256"


def get_embedding_function(backend: str):
    if backend == "hash":
        return HashEmbedding()
    if backend == "minilm":
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        return ONNXMiniLM_L6_V2()
    raise ValueError(f"Unknown embedding backend: {backend}")
