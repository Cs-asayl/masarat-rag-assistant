"""Whole-passage context selection within a visible budget."""
from app.retrieval import Hit


def select_context(hits: list[Hit], budget_words: int) -> tuple[list[Hit], list[str], int]:
    """Walk hits in rank order and keep each WHOLE passage that still fits.

    Returns (selected_hits, omitted_chunk_ids, used_words).
    Never truncate a passage: a cut condition can change its meaning.
    """
    # >>> SOLUTION M4: iterate in rank order; skip (and record) any passage
    # >>> SOLUTION M4: whose word_count exceeds the remaining budget.
    selected: list[Hit] = []
    omitted: list[str] = []
    used = 0
    for hit in hits:
        if used + hit.word_count <= budget_words:
            selected.append(hit)
            used += hit.word_count
        else:
            omitted.append(hit.chunk_id)
    return selected, omitted, used
    # <<< SOLUTION
