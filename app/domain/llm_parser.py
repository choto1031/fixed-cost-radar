"""LLM response parsing."""

from dataclasses import dataclass
from typing import Callable


@dataclass
class ParseMetrics:
    call_count: int = 0
    failure_count: int = 0
    discarded_count: int = 0
    fallback_count: int = 0


@dataclass
class ParseResult:
    items: list[dict]
    metrics: ParseMetrics


def parse_payment_text(
    text: str,
    *,
    llm_call: Callable[..., str],
    api_key: str | None,
    base_url: str,
    model: str,
    metrics: ParseMetrics | None = None,
) -> ParseResult:
    raise NotImplementedError

