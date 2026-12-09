from app.domain.llm_parser import ParseMetrics, chatkhu_call_from_env, parse_payment_text


def test_non_json_response_is_retried_once_with_injected_fake_client() -> None:
    responses = ["not json", '{"items": [{"service_name": "Netflix", "amount": 17000, "payment_day": 15, "cycle": "monthly"}]}']
    calls = []

    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        calls.append(prompt)
        return responses.pop(0)

    result = parse_payment_text(
        "Netflix 결제 17,000원, 15일",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    assert len(calls) == 2
    assert result.items[0]["service_name"] == "Netflix"


def test_invalid_amount_date_and_cycle_items_are_discarded_and_counted() -> None:
    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        return '{"items": [' \
            '{"service_name": "A", "amount": 8888, "payment_day": 10, "cycle": "monthly"},' \
            '{"service_name": "B", "amount": 1000, "payment_day": 10, "cycle": "monthly"},' \
            '{"service_name": "C", "amount": 3000, "payment_day": 0, "cycle": "yearly"},' \
            '{"service_name": "D", "amount": 4000, "payment_day": 32, "cycle": "monthly"},' \
            '{"service_name": "E", "amount": 5000, "payment_day": 20, "cycle": "weekly"}' \
            ']}'

    result = parse_payment_text(
        "A 9,999원, B 1,000원, C 3,000원, D 4,000원, E 5,000원",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    assert result.items == [
        {"service_name": "B", "amount": 1000, "payment_day": 10, "cycle": "monthly"}
    ]
    assert result.metrics.discarded_count == 4


def test_missing_key_uses_regex_fallback_without_calling_llm() -> None:
    calls = []

    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        calls.append(prompt)
        return "{}"

    result = parse_payment_text(
        "2025년 5월 15일 17,000원 결제",
        llm_call=fake_llm,
        api_key=None,
        base_url="https://example.invalid",
        model="test-model",
    )

    assert calls == []
    assert result.items == [{"service_name": "미분류", "amount": 17000, "payment_day": 15}]
    assert result.metrics.fallback_count == 1


def test_two_failed_llm_attempts_use_regex_fallback_and_update_metrics() -> None:
    metrics = ParseMetrics()

    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        raise RuntimeError("temporary failure")

    result = parse_payment_text(
        "2025년 6월 3일 8,500원 결제",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
        metrics=metrics,
    )

    assert result.items == [{"service_name": "미분류", "amount": 8500, "payment_day": 3}]
    assert metrics.call_count == 2
    assert metrics.failure_count == 2
    assert metrics.discarded_count == 0
    assert metrics.fallback_count == 1


def test_fallback_extracts_day_from_month_slash_day_and_bracketed_service_name() -> None:
    result = parse_payment_text(
        "[넷플릭스] 12/15 정기결제 13,500원 승인",
        llm_call=lambda **kwargs: "unreachable",
        api_key=None,
        base_url="",
        model="",
    )

    assert result.items == [{
        "service_name": "넷플릭스",
        "amount": 13500,
        "payment_day": 15,
    }]


def test_fallback_extracts_day_from_day_only_and_monthly_day_formats() -> None:
    for text, expected_day in [
        ("25일 결제 8,000원", 25),
        ("매월 3일 9,900원 결제", 3),
        ("1/15 10,000원 결제", 15),
    ]:
        result = parse_payment_text(
            text,
            llm_call=lambda **kwargs: "unreachable",
            api_key=None,
            base_url="",
            model="",
        )

        assert result.items[0]["service_name"] == "미분류"
        assert result.items[0]["payment_day"] == expected_day
        assert result.items[0]["amount"] > 0


def test_fallback_keeps_item_for_missing_date_and_marks_confirmation_needed() -> None:
    result = parse_payment_text(
        "[넷플릭스] 정기결제 13,500원 승인",
        llm_call=lambda **kwargs: "unreachable",
        api_key=None,
        base_url="",
        model="",
    )

    assert result.items == [{
        "service_name": "넷플릭스",
        "amount": 13500,
        "payment_day": None,
        "needs_confirmation": True,
    }]


def test_chatkhu_call_reaches_fake_openai_with_environment_configuration(monkeypatch) -> None:
    monkeypatch.setenv("FACTCHAT_API_KEY", "env-key")
    monkeypatch.setenv("FACTCHAT_BASE_URL", "https://factchat.example/v1")
    monkeypatch.setenv("FACTCHAT_MODEL", "gpt-test")
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {"choices": [type("Choice", (), {"message": type("Message", (), {"content": "{}"})()})()]})()

    class FakeOpenAI:
        def __init__(self, *, api_key, base_url):
            captured["api_key"] = api_key
            captured["base_url"] = base_url
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()

    import openai
    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    result = parse_payment_text(
        "테스트 결제",
        llm_call=chatkhu_call_from_env,
        api_key="env-key",
        base_url="",
        model="",
    )

    assert result.items == []
    assert captured["api_key"] == "env-key"
    assert captured["base_url"] == "https://factchat.example/v1"
    assert captured["model"] == "gpt-test"


def test_llm_parser_extracts_json_object_from_code_block_and_surrounding_text() -> None:
    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        return '결제 내역을 확인했습니다.\n```json\n{"items": [{"service_name": "Netflix", "amount": 17000, "payment_day": 15, "cycle": "monthly"}]}\n```\n추가 설명입니다.'

    result = parse_payment_text(
        "Netflix 17,000원 15일",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    assert result.items == [{
        "service_name": "Netflix",
        "amount": 17000,
        "payment_day": 15,
        "cycle": "monthly",
    }]


def test_empty_llm_response_is_retried_once_then_uses_fallback() -> None:
    calls = []

    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        calls.append(prompt)
        return ""

    result = parse_payment_text(
        "[Netflix] 15일 17,000원 결제",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    assert len(calls) == 2
    assert result.items == [{
        "service_name": "Netflix",
        "amount": 17000,
        "payment_day": 15,
    }]
    assert result.metrics.fallback_count == 1


def test_single_payment_object_is_normalized_to_one_item_list() -> None:
    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        return '{"service_name": "Netflix", "amount": 17000, "payment_day": 15, "cycle": "monthly"}'

    result = parse_payment_text(
        "Netflix 17,000원 15일",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    assert result.items == [{
        "service_name": "Netflix",
        "amount": 17000,
        "payment_day": 15,
        "cycle": "monthly",
    }]


def test_empty_or_fully_invalid_items_fall_back_instead_of_returning_empty() -> None:
    responses = [
        '{"items": []}',
        '{"items": [{"service_name": "Netflix", "amount": 999, "payment_day": 99, "cycle": "weekly"}]}',
    ]

    def fake_llm(prompt: str, *, base_url: str, model: str, api_key: str) -> str:
        return responses.pop(0)

    empty_result = parse_payment_text(
        "[Netflix] 15일 17,000원 결제",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )
    invalid_result = parse_payment_text(
        "[Netflix] 15일 17,000원 결제",
        llm_call=fake_llm,
        api_key="test-key",
        base_url="https://example.invalid",
        model="test-model",
    )

    expected = [{"service_name": "Netflix", "amount": 17000, "payment_day": 15}]
    assert empty_result.items == expected
    assert empty_result.metrics.fallback_count == 1
    assert invalid_result.items == expected
    assert invalid_result.metrics.fallback_count == 1

