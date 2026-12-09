"""LLM response parsing."""

from dataclasses import dataclass
import json
import logging
import os
import re
from typing import Callable


logger = logging.getLogger(__name__)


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


def chatkhu_call_from_env(
    prompt: str,
    *,
    base_url: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
) -> str:
    """Call the OpenAI-compatible ChatKHU endpoint using environment settings."""
    from openai import OpenAI

    api_key = api_key or os.getenv("FACTCHAT_API_KEY")
    base_url = base_url or os.getenv("FACTCHAT_BASE_URL")
    model = model or os.getenv("FACTCHAT_MODEL")
    if not api_key or not base_url or not model:
        raise RuntimeError("ChatKHU configuration is incomplete")

    client = OpenAI(api_key=api_key, base_url=base_url)
    request = {
        "model": model,
        "messages": [
            {"role": "system", "content": '설명 없이 JSON 객체 하나만 출력하세요. 응답 형식은 {"items": [{"service_name": "서비스명", "amount": 1000, "payment_day": 1, "cycle": "monthly"}]} 입니다.'},
            {"role": "user", "content": prompt},
        ],
        "max_completion_tokens": 2000,
    }
    try:
        response = client.chat.completions.create(**request, response_format={"type": "json_object"})
    except Exception as error:
        _log_llm_error(error, "JSON response format request failed")
        try:
            response = client.chat.completions.create(**request)
        except Exception as retry_error:
            _log_llm_error(retry_error, "request without response format failed")
            raise
    return response.choices[0].message.content or ""


def _log_llm_error(error: Exception, context: str) -> None:
    status_code = getattr(error, "status_code", None)
    message = str(error)
    if len(message) > 500:
        message = message[:500] + "..."
    logger.warning(
        "ChatKHU LLM failure: context=%s exception=%s status_code=%s message=%s",
        context,
        type(error).__name__,
        status_code if status_code is not None else "unknown",
        message,
    )


def _log_response_parse_failure(response: str) -> None:
    logger.warning(
        "ChatKHU response parse failure: response_length=%s response_prefix=%r",
        len(response),
        response[:80],
    )


def _log_zero_items(payload: dict) -> None:
    logger.warning(
        "ChatKHU response contained no valid items: top_level_keys=%s",
        sorted(payload.keys()),
    )


def _extract_json_object(response: str) -> dict | None:
    decoder = json.JSONDecoder()
    for index, character in enumerate(response):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(response[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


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
    payload: dict | None = None
    for _ in range(2):
        active_metrics.call_count += 1
        try:
            response_text = llm_call(
                text,
                base_url=base_url,
                model=model,
                api_key=api_key,
            )
            payload = _extract_json_object(response_text)
            if payload is None:
                _log_response_parse_failure(response_text)
                raise json.JSONDecodeError("No JSON object found", response_text, 0)
            break
        except Exception as error:
            active_metrics.failure_count += 1
            _log_llm_error(error, f"parse attempt {active_metrics.call_count} failed")
            response_text = None
            payload = None

    if response_text is None:
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)

    if payload is None:
        _log_response_parse_failure(response_text or "")
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)

    if isinstance(payload.get("items"), list):
        raw_items = payload["items"]
    elif all(key in payload for key in ("service_name", "amount", "payment_day", "cycle")):
        raw_items = [payload]
    else:
        raw_items = []

    valid_items = []
    source_amounts = {
        int(value.replace(",", ""))
        for value in re.findall(r"([0-9][0-9,]*)\s*원", text)
    }
    for item in raw_items:
        if not _valid_item(item, source_amounts):
            active_metrics.discarded_count += 1
            continue
        valid_items.append(item)
    if not valid_items:
        _log_zero_items(payload)
        return ParseResult(_regex_fallback(text, active_metrics), active_metrics)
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

