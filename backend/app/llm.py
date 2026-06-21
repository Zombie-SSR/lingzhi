import json
import re
from typing import Any

import httpx
from openai import APIConnectionError, APIStatusError, AsyncOpenAI

from .config import Settings


SYSTEM_PROMPT = """你是情绪分析引擎。分析用户当下表达，只返回一个 JSON 对象，不要 Markdown。
字段必须是：
label: 简洁中文复合情绪标签；explanation: 35字以内、温和且不做诊断的解释；
intensity: 0到1；valence: -1到1；arousal: 0到1；keywords: 最多5个中文词；
scores: 包含 joy, calm, sadness, anxiety, anger, loneliness, excitement, confusion 八个0到1数值；
safety: normal、concern 或 crisis。只有表达明确自伤、自杀或伤害他人的即时意图时使用 crisis；有明显绝望但无即时意图时使用 concern。
不要把情绪判断写成医学诊断，不要添加未要求字段。"""


class LLMError(RuntimeError):
    pass


def _friendly_status_error(provider: str, status: int, payload: Any) -> LLMError:
    message = ""
    code = ""
    detail = payload.get("error", payload) if isinstance(payload, dict) else {}
    if isinstance(detail, dict):
        message = str(detail.get("message", ""))
        code = str(detail.get("code") or detail.get("type") or "")

    if status == 429 and code == "insufficient_quota":
        return LLMError(f"{provider} 项目额度不足，请在服务商控制台检查账单、余额和项目预算")
    if status == 429:
        return LLMError(f"{provider} 请求过于频繁，请稍后重试")
    if status in (401, 403):
        return LLMError(f"{provider} API 密钥无效或没有当前模型的访问权限")
    detail_text = f"：{message}" if message else ""
    return LLMError(f"{provider} 请求失败（HTTP {status}）{detail_text}")


def _friendly_http_error(provider: str, exc: httpx.HTTPStatusError) -> LLMError:
    try:
        payload = exc.response.json()
    except (ValueError, TypeError):
        payload = {}
    return _friendly_status_error(provider, exc.response.status_code, payload)


def _friendly_openai_error(exc: APIStatusError) -> LLMError:
    return _friendly_status_error("OpenAI", exc.status_code, exc.body)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not match:
            raise LLMError("模型没有返回有效 JSON")
        return json.loads(match.group(0))


async def analyze_with_llm(text: str, settings: Settings) -> tuple[dict[str, Any], str]:
    provider = settings.llm_provider.lower()
    if provider == "openai":
        return await _openai(text, settings), "openai"
    if provider == "anthropic":
        return await _anthropic(text, settings), "anthropic"
    raise LLMError("当前为 mock 模式")


async def _openai(text: str, settings: Settings) -> dict[str, Any]:
    if not settings.openai_api_key:
        raise LLMError("缺少 OPENAI_API_KEY")
    client = AsyncOpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        timeout=25.0,
    )
    try:
        response = await client.responses.create(
            model=settings.openai_model,
            instructions=SYSTEM_PROMPT,
            input=text,
        )
        return _extract_json(response.output_text)
    except APIStatusError as exc:
        raise _friendly_openai_error(exc) from exc
    except APIConnectionError as exc:
        raise LLMError(f"OpenAI 请求失败: {exc}") from exc
    except (AttributeError, json.JSONDecodeError) as exc:
        raise LLMError(f"OpenAI 响应解析失败: {exc}") from exc
    finally:
        await client.close()


async def _anthropic(text: str, settings: Settings) -> dict[str, Any]:
    if not settings.anthropic_api_key:
        raise LLMError("缺少 ANTHROPIC_API_KEY")
    url = f"{settings.anthropic_base_url.rstrip('/')}/v1/messages"
    payload = {
        "model": settings.anthropic_model,
        "max_tokens": 700,
        "temperature": 0.2,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": text}],
    }
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.post(
                url,
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
        return _extract_json(response.json()["content"][0]["text"])
    except httpx.HTTPStatusError as exc:
        raise _friendly_http_error("Anthropic", exc) from exc
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
        raise LLMError(f"Anthropic 请求失败: {exc}") from exc
