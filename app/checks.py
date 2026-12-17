"""Output checks applied after generation and before responding."""
from app.errors import ProviderError
from app.llm import ModelResult


def check_result(result: ModelResult, selected_ids: list[str]) -> ModelResult:
    """Enforce the output contract.

    - answered: answer must be non-blank, citations non-empty, and every cited
      ID must be in the selected context.
    - insufficient_evidence: answer and citations are cleared.
    Any violation is a provider_error (502), not a no-answer.
    """
    # >>> SOLUTION M6: implement the blank-answer check and the citation
    # >>> SOLUTION M6: membership check: set(citations) <= set(selected_ids).
    if result.status == "insufficient_evidence":
        return ModelResult("insufficient_evidence", "", [], result.model_used)
    if not result.answer.strip():
        raise ProviderError("blank_answer")
    if not result.citations:
        raise ProviderError("missing_citation")
    if not set(result.citations) <= set(selected_ids):
        raise ProviderError("citation_not_in_context")
    # de-duplicate while keeping order
    seen, cites = set(), []
    for c in result.citations:
        if c not in seen:
            seen.add(c)
            cites.append(c)
    return ModelResult("answered", result.answer.strip(), cites, result.model_used)
    # <<< SOLUTION
