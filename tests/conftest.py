import pytest


@pytest.fixture(autouse=True)
def clear_chatkhu_environment(monkeypatch):
    """Keep tests independent from credentials configured in the shell."""
    for name in ("FACTCHAT_API_KEY", "FACTCHAT_BASE_URL", "FACTCHAT_MODEL"):
        monkeypatch.delenv(name, raising=False)
