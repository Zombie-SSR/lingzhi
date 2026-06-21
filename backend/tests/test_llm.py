import httpx

from app.llm import _friendly_http_error


def make_status_error(status: int, payload: dict) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.example.test/v1/messages")
    response = httpx.Response(status, request=request, json=payload)
    return httpx.HTTPStatusError("request failed", request=request, response=response)


def test_quota_error_is_actionable() -> None:
    error = make_status_error(
        429,
        {"error": {"message": "quota exceeded", "type": "insufficient_quota", "code": "insufficient_quota"}},
    )
    assert "项目额度不足" in str(_friendly_http_error("OpenAI", error))


def test_auth_error_is_actionable() -> None:
    error = make_status_error(401, {"error": {"message": "invalid key"}})
    assert "API 密钥无效" in str(_friendly_http_error("OpenAI", error))
