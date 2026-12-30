"""Task 2: valid JSON without native structured output (no response_format)."""
import json
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .client import Client, LLMError
from .trace import quarantine

M = TypeVar("M", bound=BaseModel)

# Token-level grammar, only used with vLLM (LOCAL_GRAMMAR=vllm).
GBNF = r'''root ::= "{" ws "\"answer\"" ws ":" ws string ws "," ws "\"confidence\"" ws ":" ws number ws "}"
string ::= "\"" ([^"\\\x00-\x1f] | "\\" ["\\/bfnrt])* "\""
number ::= "0" ("." [0-9]+)? | "1" ("." "0"+)?
ws ::= [ \t\n]*'''


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str = Field(min_length=1, max_length=2000)
    confidence: float = Field(ge=0, le=1)


def parse_strict(raw: str, schema: type[M]) -> M:
    """Exactly one JSON object (a surrounding code fence is tolerated), matching the schema."""
    text = raw.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()
    return schema.model_validate(json.loads(text))


def ask_json(client: Client, messages: list[dict], schema: type[M], extra: dict | None = None) -> M:
    """Validate, show the model its error, and retry up to the step limit."""
    history = list(messages)
    for step in range(1, client.s.max_steps + 1):
        raw = client.chat(history, extra).text
        try:
            result = parse_strict(raw, schema)
            client.tracer.event("validation_ok", f"valid {schema.__name__} on step {step}")
            return result
        except (json.JSONDecodeError, ValidationError) as exc:
            problem = str(exc).splitlines()[0]
            quarantine(client.tracer, f"step {step}: {problem}", raw)
            history = [*messages, {"role": "assistant", "content": raw[:1000]},
                       {"role": "user", "content": f"Invalid: {problem}. Reply with ONLY the JSON object."}]
    msg = f"STEP LIMIT reached: no valid JSON in {client.s.max_steps} attempts"
    client.tracer.event("step_limit", msg)
    raise LLMError(msg)


def answer_question(client: Client, question: str) -> Answer:
    system = ('Reply with ONE JSON object and nothing else: {"answer": "<string>", '
              '"confidence": <number 0 to 1>}')
    use_grammar = client.s.grammar == "vllm" and client.target == "local"
    extra = {"structured_outputs": {"grammar": GBNF}} if use_grammar else None
    return ask_json(client, [{"role": "system", "content": system}, {"role": "user", "content": question}],
                    Answer, extra)
