"""LLM response parsing."""

from dataclasses import dataclass
import json
import os
import re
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


def chatkhu_call_from_env(prompt: str) -> str:
    """Call the OpenAI-compatible ChatKHU endpoint using environment settings."""
    from openai import OpenAI

    api_key = os.getenv("FACTCHAT_API_KEY")
    base_url = os.getenv("FACTCHAT_BASE_URL")
    model = os.getenv("FACTCHAT_MODEL")
    if not api_key or not base_url or not model:
        raise RuntimeError("ChatKHU configuration is incomplete")

    client = OpenAI(api_key=api_key, base_url=base_url)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content or ""


def parse_payment_text(
    text: str,
    *,
    llm_call: Callable[..., str],
    api_key: str | None,
    base_url: str,
    model: str,
    metrics: ParseMetrics | None = None,
) -> ParseResult:
    active_metrics = metrics or ParseMetrics()

    if not api_key:
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)

    response_text: str | None = None
    for _ in range(2):
        active_metrics.call_count += 1
        try:
            response_text = llm_call(
                text,
                base_url=base_url,
                model=model,
                api_key=api_key,
            )
            json.loads(response_text)
            break
        except (Exception, json.JSONDecodeError):
            active_metrics.failure_count += 1
            response_text = None

    if response_text is None:
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)

    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError:
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)

    valid_items = []
    source_amounts = {
        int(value.replace(",", ""))
        for value in re.findall(r"([0-9][0-9,]*)\s*원", text)
    }
    for item in payload.get("items", []):
        if not _valid_item(item, source_amounts):
            active_metrics.discarded_count += 1
            continue
        valid_items.append(item)
    return ParseResult(valid_items, active_metrics)


def _valid_item(item: object, source_amounts: set[int]) -> bool:
    if not isinstance(item, dict):
        return False
    amount = item.get("amount")
    payment_day = item.get("payment_day")
    cycle = item.get("cycle")
    return (
        isinstance(item.get("service_name"), str)
        and isinstance(amount, int)
        and not isinstance(amount, bool)
        and amount in source_amounts
        and isinstance(payment_day, int)
        and not isinstance(payment_day, bool)
        and 1 <= payment_day <= 31
        and cycle in {"monthly", "yearly"}
    )


def _regex_fallback(text: str, metrics: ParseMetrics) -> list[dict]:
    metrics.fallback_count += 1
    amount_match = re.search(r"([0-9][0-9,]*)\s*원", text)
    service_match = re.search(r"\[([^\]]+)\]", text)
    day_match = re.search(r"\d{1,2}\s*/\s*(\d{1,2})", text)
    if day_match is None:
        day_match = re.search(r"(?:매월\s*)?(\d{1,2})\s*일", text)
    if amount_match is None:
        return []
    item = {
        "service_name": service_match.group(1).strip() if service_match else "미분류",
        "amount": int(amount_match.group(1).replace(",", "")),
        "payment_day": int(day_match.group(1)) if day_match else None,
    }
    if day_match is None:
        item["needs_confirmation"] = True
    return [item]

