import math
import re
from typing import Any

from .config import Settings
from .llm import LLMError, analyze_with_llm
from .schemas import EMOTION_KEYS, EmotionAnalysis


LEXICON = {
    "joy": ("开心", "高兴", "快乐", "幸福", "不错", "顺利", "喜欢", "笑"),
    "calm": ("平静", "安心", "放松", "安稳", "释然"),
    "sadness": ("难过", "伤心", "失落", "哭", "低落", "遗憾", "痛苦"),
    "anxiety": ("焦虑", "担心", "紧张", "害怕", "压力", "不安", "慌"),
    "anger": ("生气", "愤怒", "烦死", "讨厌", "气死", "火大"),
    "loneliness": ("孤独", "孤单", "没人", "一个人", "不被理解", "想找人"),
    "excitement": ("激动", "兴奋", "期待", "迫不及待", "太棒"),
    "confusion": ("迷茫", "困惑", "不知道", "怎么办", "纠结", "看不懂"),
}

LABELS = {
    "joy": "轻快喜悦",
    "calm": "平静松弛",
    "sadness": "低落失意",
    "anxiety": "紧张焦虑",
    "anger": "烦躁愤怒",
    "loneliness": "孤独渴望",
    "excitement": "兴奋期待",
    "confusion": "迷茫纠结",
}

NEGATIVE = {"sadness", "anxiety", "anger", "loneliness", "confusion"}
CRISIS_TERMS = ("不想活", "想死", "自杀", "结束生命", "杀了他", "伤害自己")
CONCERN_TERMS = ("绝望", "撑不住", "活着没意思", "没有希望")


def fallback_analysis(text: str, warning: str | None = None) -> EmotionAnalysis:
    lowered = text.lower()
    raw = {key: 0.06 for key in EMOTION_KEYS}
    hits: dict[str, list[str]] = {key: [] for key in EMOTION_KEYS}
    for emotion, words in LEXICON.items():
        for word in words:
            count = lowered.count(word)
            if count:
                raw[emotion] += min(0.65, 0.22 * count)
                hits[emotion].append(word)

    if all(value == 0.06 for value in raw.values()):
        raw["calm"] = 0.32
        raw["confusion"] = 0.18
    total = math.sqrt(sum(value * value for value in raw.values())) or 1
    scores = {key: round(min(1, value / total), 3) for key, value in raw.items()}
    ranked = sorted(scores, key=scores.get, reverse=True)
    primary = ranked[0]
    secondary = ranked[1]
    label = LABELS[primary]
    if scores[secondary] > 0.35 and secondary != "calm":
        label = f"{label} · {LABELS[secondary]}"

    negative_weight = sum(scores[key] for key in NEGATIVE)
    positive_weight = scores["joy"] + scores["calm"] + scores["excitement"]
    valence = max(-1, min(1, (positive_weight - negative_weight) / 2))
    arousal = max(scores["anxiety"], scores["anger"], scores["excitement"])
    punctuation_boost = min(0.2, len(re.findall(r"[!！?？]", text)) * 0.04)
    intensity = min(1, scores[primary] * 0.82 + punctuation_boost)
    keywords = [word for key in ranked for word in hits[key]][:5]
    if not keywords:
        keywords = [part for part in re.split(r"[，。！？,.!?\s]+", text) if len(part) >= 2][:3]

    safety = "normal"
    if any(term in text for term in CRISIS_TERMS):
        safety = "crisis"
    elif any(term in text for term in CONCERN_TERMS):
        safety = "concern"

    explanations = {
        "joy": "文字里有明显的愉快和分享欲。",
        "calm": "表达整体平稳，像是在梳理此刻的感受。",
        "sadness": "文字里有失落感，希望有人接住这份心情。",
        "anxiety": "你似乎在面对不确定和持续的紧绷感。",
        "anger": "表达里有受挫后的烦躁，需要被认真听见。",
        "loneliness": "你在期待陪伴，也希望此刻有人能理解。",
        "excitement": "能感到很强的期待感和想要分享的冲动。",
        "confusion": "你像是处在几个方向之间，暂时还没想清。",
    }
    return EmotionAnalysis(
        label=label,
        explanation=explanations[primary],
        intensity=round(intensity, 3),
        valence=round(valence, 3),
        arousal=round(arousal, 3),
        keywords=keywords,
        scores=scores,
        safety=safety,
        source="fallback",
        warning=warning,
    )


async def analyze_emotion(text: str, settings: Settings) -> EmotionAnalysis:
    try:
        payload, source = await analyze_with_llm(text, settings)
        payload["source"] = source
        payload["warning"] = None
        return EmotionAnalysis.model_validate(payload)
    except (LLMError, ValueError, TypeError) as exc:
        if not settings.emotion_fallback_enabled:
            raise
        return fallback_analysis(text, f"AI 服务暂时不可用，已使用本地分析：{exc}")


def similarity(left: EmotionAnalysis, right: EmotionAnalysis) -> float:
    a = [getattr(left.scores, key) for key in EMOTION_KEYS]
    b = [getattr(right.scores, key) for key in EMOTION_KEYS]
    denominator = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    cosine = sum(x * y for x, y in zip(a, b)) / denominator if denominator else 0
    valence = 1 - abs(left.valence - right.valence) / 2
    arousal = 1 - abs(left.arousal - right.arousal)
    intensity = 1 - abs(left.intensity - right.intensity)
    return round(max(0, min(1, cosine * 0.65 + valence * 0.15 + arousal * 0.1 + intensity * 0.1)), 3)


def match_reason(left: EmotionAnalysis, right: EmotionAnalysis) -> str:
    shared = sorted(
        EMOTION_KEYS,
        key=lambda key: min(getattr(left.scores, key), getattr(right.scores, key)),
        reverse=True,
    )[:2]
    names = "、".join(LABELS[key] for key in shared)
    return f"你们都带着相近的{names}，情绪节奏比较同频"
