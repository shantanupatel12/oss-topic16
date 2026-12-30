"""One guarded path to any OpenAI-compatible server: budget, timeout, retry, trace."""
import random
import time
from dataclasses import dataclass

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from .config import Settings
from .trace import Tracer

# USD per 1M tokens (input, output) for the hosted model. Check the provider's price page.
HOSTED_PRICE = (0.15, 0.60)


class LLMError(Exception):
    """Expected, handled failure."""


class BudgetExceeded(LLMError):
    pass


@dataclass
class Reply:
    text: str
    latency_s: float
    tokens_in: int
    tokens_out: int
    cost_usd: float


class Client:
    def __init__(self, settings: Settings, tracer: Tracer, target: str = "local", sleep=time.sleep) -> None:
        self.s, self.tracer, self.target, self.sleep = settings, tracer, target, sleep
        local = target == "local"
        self.model = settings.local_model if local else settings.hosted_model
        key = "ollama" if local else settings.hosted_key
        if not key:
            raise LLMError("OPENAI_API_KEY is not set; the hosted model is unavailable")
        self.sdk = OpenAI(base_url=settings.local_url if local else settings.hosted_url, api_key=key,
                          timeout=settings.timeout_s, max_retries=0)

    def chat(self, messages: list[dict], extra: dict | None = None) -> Reply:
        estimate = sum(len(m["content"]) for m in messages) // 3 + 1
        if estimate > self.s.max_input_tokens:
            msg = f"BUDGET REJECTED: about {estimate} tokens > limit {self.s.max_input_tokens}; not sent"
            self.tracer.event("budget_rejected", msg)
            raise BudgetExceeded(msg)
        for attempt in range(1, self.s.attempts + 1):
            self.tracer.event("model_request", f"{self.target} {self.model} attempt {attempt}/{self.s.attempts}")
            start = time.perf_counter()
            try:
                res = self.sdk.chat.completions.create(
                    model=self.model, messages=messages, temperature=0,
                    max_tokens=self.s.max_output_tokens, extra_body=extra)
                return self._reply(res, time.perf_counter() - start)
            except APITimeoutError:
                reason = f"TIMEOUT fired after {self.s.timeout_s}s"
                self.tracer.event("timeout", reason)
            except APIConnectionError:
                reason = f"cannot connect to {self.target} server"
                self.tracer.event("error", reason)
            except APIStatusError as exc:
                reason = f"HTTP {exc.status_code}"
                self.tracer.event("error", reason)
                if exc.status_code not in (408, 429, 500, 502, 503, 504):
                    raise LLMError(f"{self.target}: {reason}") from exc
            if attempt < self.s.attempts:
                delay = self.s.backoff_s * 2 ** (attempt - 1) * (1 + random.random() / 4)
                self.tracer.event("retry", f"RETRY {attempt} in {delay:.2f}s after {reason}")
                self.sleep(delay)
        self.tracer.event("retry_exhausted", f"RETRY CAP reached: {reason}")
        raise LLMError(f"{self.target}: gave up after {self.s.attempts} attempts: {reason}")

    def _reply(self, res, latency: float) -> Reply:
        if not res.choices or not res.choices[0].message.content:
            raise LLMError("empty model response")
        tin = res.usage.prompt_tokens if res.usage else 0
        tout = res.usage.completion_tokens if res.usage else 0
        price = HOSTED_PRICE if self.target == "hosted" else (0.0, 0.0)
        cost = (tin * price[0] + tout * price[1]) / 1e6
        self.tracer.event("model_response", f"{latency:.3f}s, {tin} in / {tout} out",
                          latency_s=latency, tokens_in=tin, tokens_out=tout, cost_usd=cost)
        return Reply(res.choices[0].message.content, latency, tin, tout, cost)
