"""Task 5: use the hosted model when local fails, is invalid, or is unsure."""
from .client import Client, LLMError
from .jsonmode import answer_question
from .trace import Tracer


def route(local: Client, make_hosted, question: str, tracer: Tracer) -> dict:
    try:
        result = answer_question(local, question)
        if result.confidence >= local.s.min_confidence:
            tracer.event("route", "local accepted")
            return {"source": "local", **result.model_dump()}
        reason = f"low confidence {result.confidence}"
    except LLMError as exc:
        reason = str(exc)
    tracer.event("fallback", f"FALLBACK to hosted: {reason}")
    result = answer_question(make_hosted(), question)  # hosted output is validated too
    return {"source": "hosted", "fallback_reason": reason, **result.model_dump()}
