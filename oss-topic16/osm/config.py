"""All settings and keys come from environment variables."""
import os
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def out_dir() -> Path:
    return Path(os.environ.get("OSM_OUTPUT_DIR", str(ROOT)))


@dataclass(frozen=True)
class Settings:
    local_url: str
    local_model: str
    hosted_url: str
    hosted_model: str
    hosted_key: str
    timeout_s: float = 120.0
    attempts: int = 3
    backoff_s: float = 1.0
    max_steps: int = 5
    max_input_tokens: int = 4000
    max_output_tokens: int = 300
    min_confidence: float = 0.6
    grammar: str = ""  # "vllm" sends a GBNF grammar with the request
    mode: str = "live"

    def __repr__(self) -> str:
        return f"Settings(local={self.local_model}, hosted={self.hosted_model}, mode={self.mode})"

    def with_(self, **kw: object) -> "Settings":
        return replace(self, **kw)


def load() -> Settings:
    e = os.environ.get
    return Settings(
        local_url=e("LOCAL_BASE_URL", "http://localhost:11434/v1"),
        local_model=e("LOCAL_MODEL", "qwen2.5:7b-instruct"),
        hosted_url=e("HOSTED_BASE_URL", "https://api.openai.com/v1"),
        hosted_model=e("HOSTED_MODEL", "gpt-4o-mini"),
        hosted_key=e("OPENAI_API_KEY", ""),
        timeout_s=float(e("LLM_TIMEOUT_S", "120")),
        grammar=e("LOCAL_GRAMMAR", ""),
    )
