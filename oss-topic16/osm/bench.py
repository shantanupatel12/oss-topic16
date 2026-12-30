"""Task 4: latency, tokens/sec, quality and cost on 20 prompts."""
import math
import re
import statistics

from .client import Client, LLMError

PROMPTS = [
    ("What is 17 + 25?", "42"), ("What is 9 * 8?", "72"), ("What is 100 - 37?", "63"),
    ("What is 144 / 12?", "12"), ("Capital of France?", "paris"), ("Capital of Japan?", "tokyo"),
    ("Capital of India?", "delhi"), ("Chemical symbol for water?", "h2o"), ("Chemical symbol for gold?", "au"),
    ("How many days are in a leap year?", "366"), ("Which planet is known as the red planet?", "mars"),
    ("What is the largest ocean?", "pacific"), ("Opposite of 'hot'?", "cold"), ("Plural of 'mouse'?", "mice"),
    ("First three prime numbers?", "2, 3, 5"), ("What gas do plants absorb?", "carbon dioxide|co2"),
    ("How many sides has a hexagon?", "6|six"), ("Who wrote Romeo and Juliet?", "shakespeare"),
    ("Boiling point of water in Celsius at sea level?", "100"), ("What is 2 to the power 10?", "1024|1,024"),
]


def is_correct(answer: str, expected: str) -> bool:
    return any(re.search(rf"(?<![\w]){re.escape(x)}(?![\w])", answer.lower()) for x in expected.split("|"))


def run_benchmark(client: Client, limit: int = 20) -> dict:
    rows = []
    for question, expected in PROMPTS[:limit]:
        try:
            r = client.chat([{"role": "user", "content": question + " Answer briefly."}])
            rows.append({"prompt": question, "ok": True, "correct": is_correct(r.text, expected),
                         "latency_s": r.latency_s, "tokens_out": r.tokens_out, "cost_usd": r.cost_usd})
        except LLMError as exc:
            rows.append({"prompt": question, "ok": False, "correct": False, "error": str(exc)})
    good = [r for r in rows if r["ok"]]
    lat = sorted(r["latency_s"] for r in good)
    total = sum(lat)
    summary = {
        "target": client.target, "model": client.model, "prompts": len(rows), "errors": len(rows) - len(good),
        "quality": f"{sum(r['correct'] for r in rows)}/{len(rows)}",
        "p50_s": round(statistics.median(lat), 3) if lat else None,
        "p95_s": round(lat[math.ceil(0.95 * len(lat)) - 1], 3) if lat else None,
        "tokens_per_s": round(sum(r["tokens_out"] for r in good) / total, 1) if total else None,
        "cost_usd": round(sum(r["cost_usd"] for r in good), 6),
    }
    return {"summary": summary, "rows": rows}
