"""Mature-era weighted stratified sampling and 5-scene heuristic classification."""

from __future__ import annotations

import re

from styleforge.ingest import count_cjk
from styleforge.models import Chapter, SCENE_TYPES, SampledExcerpt
from styleforge.stylometry import DIALOGUE_RE, SENTENCE_SPLIT_RE

ACTION_CUES = (
    "一闪", "骤然", "猛然", "轰", "斩", "劈", "刺", "格挡", "暴退", "翻滚",
    "扑", "撞", "砸", "扣住", "甩", "拔剑", "拔刀", "开枪", "炸开", "崩裂",
    "疾驰", "纵身", "闪避", "反手", "一脚", "一拳", "疾刺", "血花", "火花",
    "破空", "呼啸", "急刹", "扑倒", "跃起", "拧身",
)

PSYCHOLOGY_CUES = (
    "心头", "念头", "思绪", "沉吟", "暗想", "忖道", "莫名", "恍惚", "克制",
    "迟疑", "犹豫", "忌惮", "权衡", "算计", "怀疑", "自嘲", "冷意", "窒息",
    "不安", "心底", "回忆", "想起", "意识到", "明白", "猜测", "揣测", "博弈",
    "情绪", "压抑", "沉默", "发怔", "出神",
)

ATMOSPHERE_CUES = (
    "月色", "夜色", "暮色", "残阳", "夕阳", "晨雾", "薄雾", "细雨", "暴雨",
    "风声", "寒风", "晚风", "灯火", "烛火", "昏黄", "阴影", "倒影", "青石",
    "屋檐", "长街", "荒野", "山风", "雪花", "落叶", "潮湿", "腥味", "茶香",
    "霓虹", "窗外", "天色", "云层", "寂静", "喧嚣", "光斑", "灰蒙蒙",
)

CONFLICT_CUES = (
    "冷笑", "嗤笑", "打断", "反问", "质问", "逼问", "呵斥", "怒道", "冷声",
    "沉声", "威胁", "谈判", "交易", "条件", "底线", "凭什么", "笑话", "荒谬",
    "闭嘴", "休想", "未必", "怎么", "难道", "敢",
)

TRANSITION_CUES = (
    "次日", "翌日", "三日后", "转眼", "不久", "离开", "抵达", "一路", "消息",
    "传开", "准备", "启程", "敲门", "推门", "信件", "名单", "线索", "与此同时",
    "夜深", "天亮", "清晨", "傍晚", "回到", "走进", "走出",
)


def _cue_density(text: str, cues: tuple[str, ...], cjk_len: int) -> float:
    hits = sum(text.count(c) for c in cues)
    return hits * 1000.0 / max(1, cjk_len)


def score_scene_types(text: str) -> dict[str, float]:
    """Heuristically score a Chinese passage across the 5 narrative scene types."""
    cjk_len = count_cjk(text)
    if cjk_len == 0:
        return {scene: 0.0 for scene in SCENE_TYPES}

    dialogue_cjk = sum(count_cjk(m) for m in DIALOGUE_RE.findall(text))
    dialogue_ratio = min(1.0, dialogue_cjk / cjk_len)

    sents = [s for s in SENTENCE_SPLIT_RE.split(text.replace("……", "")) if count_cjk(s) > 0]
    short_ratio = (
        sum(1 for s in sents if count_cjk(s) <= 10) / max(1, len(sents))
    )
    avg_sent = sum(count_cjk(s) for s in sents) / max(1, len(sents))

    excl_quest = (text.count("！") + text.count("？") + text.count("!") + text.count("?")) * 1000.0 / cjk_len

    action_d = _cue_density(text, ACTION_CUES, cjk_len)
    psych_d = _cue_density(text, PSYCHOLOGY_CUES, cjk_len)
    atmos_d = _cue_density(text, ATMOSPHERE_CUES, cjk_len)
    conflict_d = _cue_density(text, CONFLICT_CUES, cjk_len)
    trans_d = _cue_density(text, TRANSITION_CUES, cjk_len)

    scores = {
        "dialogue_conflict": round(
            dialogue_ratio * 45.0 + conflict_d * 2.2 + min(20.0, excl_quest * 1.4), 2
        ),
        "action_combat": round(
            action_d * 3.0 + short_ratio * 35.0 + max(0.0, (20.0 - avg_sent) * 1.2) - dialogue_ratio * 10.0,
            2,
        ),
        "psychology": round(
            psych_d * 3.2 + (1.0 - dialogue_ratio) * 18.0 + min(12.0, abs(avg_sent - 20.0) * 0.4),
            2,
        ),
        "atmosphere": round(
            atmos_d * 3.5 + (1.0 - dialogue_ratio) * 20.0 + min(15.0, avg_sent * 0.4),
            2,
        ),
        "pacing_transition": round(
            trans_d * 3.0 + (1.0 - abs(dialogue_ratio - 0.25)) * 14.0 + 6.0,
            2,
        ),
    }
    return {k: max(0.0, v) for k, v in scores.items()}


def infer_scene_type(text: str) -> str:
    """Return the dominant narrative scene type for any Chinese outline, draft, or passage."""
    scores = score_scene_types(text)
    return max(scores.items(), key=lambda item: item[1])[0]


def _extract_windows(chapter: Chapter, window_chars: int = 1200) -> list[str]:
    """Slice a chapter into paragraph-aligned windows of ~window_chars CJK characters."""
    paras = [p.strip() for p in chapter.text.split("\n") if p.strip()]
    if not paras:
        return []
    if chapter.char_count <= int(window_chars * 1.35):
        return ["\n".join(paras)]

    windows: list[str] = []
    buf: list[str] = []
    buf_len = 0
    for p in paras:
        p_len = count_cjk(p) or len(p)
        if buf and buf_len + p_len > window_chars and buf_len >= int(window_chars * 0.55):
            windows.append("\n".join(buf))
            buf = [p]
            buf_len = p_len
        else:
            buf.append(p)
            buf_len += p_len
    if buf:
        text = "\n".join(buf)
        if count_cjk(text) >= int(window_chars * 0.35) or not windows:
            windows.append(text)
        else:
            windows[-1] = windows[-1] + "\n" + text
    return windows


def _select_candidate_chapters(
    chapters: list[Chapter],
    era: str,
    chapter_range: tuple[int, int] | None,
) -> list[Chapter]:
    if chapter_range is not None:
        start, end = chapter_range
        selected = [ch for ch in chapters if start <= ch.index <= end]
        return selected or chapters

    if era == "uniform" or len(chapters) <= 8:
        return chapters

    if era == "early":
        return [ch for ch in chapters if ch.era == "early"] or chapters
    if era == "late":
        return [ch for ch in chapters if ch.era == "late"] or chapters

    # Default: "mature" (80% weight on 30%..95% mature core, 20% on opening/ending anchors)
    mature = [ch for ch in chapters if 0.30 <= ch.position_ratio <= 0.95]
    outer = [ch for ch in chapters if ch not in mature]
    if not mature:
        return chapters

    # Keep all mature chapters plus evenly spaced outer anchor chapters (up to 25% of mature count)
    outer_quota = max(1, min(len(outer), max(1, len(mature) // 4)))
    if outer_quota >= len(outer):
        selected_outer = outer
    else:
        step = len(outer) / outer_quota
        selected_outer = [outer[int(i * step)] for i in range(outer_quota)]

    combined = sorted(mature + selected_outer, key=lambda c: c.index)
    return combined


def sample_excerpts(
    chapters: list[Chapter],
    era: str = "mature",
    chapter_range: tuple[int, int] | None = None,
    target_total_chars: int = 45000,
    excerpt_chars: int = 1200,
) -> list[SampledExcerpt]:
    """Stratified sampler picking high-signal excerpts across all 5 scene types."""
    candidates = _select_candidate_chapters(chapters, era=era, chapter_range=chapter_range)
    if not candidates:
        return []

    # For very large novels (e.g. 2M words = ~700 chapters), stride candidate chapters evenly
    # so we inspect ~120 evenly distributed chapters across the target range (fast & diverse)
    max_chapters_to_scan = 140
    if len(candidates) > max_chapters_to_scan:
        step = len(candidates) / max_chapters_to_scan
        candidates = [candidates[int(i * step)] for i in range(max_chapters_to_scan)]

    # Build scored candidate pool
    pool: list[tuple[Chapter, int, str, dict[str, float]]] = []
    for ch in candidates:
        windows = _extract_windows(ch, window_chars=excerpt_chars)
        for w_idx, win_text in enumerate(windows):
            if count_cjk(win_text) < 120:
                continue
            scores = score_scene_types(win_text)
            # Slight bonus for mature-era chapters when era == "mature"
            if era == "mature" and 0.30 <= ch.position_ratio <= 0.95:
                scores = {k: round(v * 1.15, 2) for k, v in scores.items()}
            # Bonus for pacing_transition at chapter boundaries
            if w_idx == 0 or w_idx == len(windows) - 1:
                scores["pacing_transition"] = round(scores["pacing_transition"] + 6.0, 2)
            pool.append((ch, w_idx, win_text, scores))

    if not pool:
        return []

    per_scene_budget = max(excerpt_chars, target_total_chars // len(SCENE_TYPES))
    used_keys: set[tuple[int, int]] = set()
    chapter_hits: dict[int, int] = {}
    selected: list[SampledExcerpt] = []

    # Round-robin scene allocation for balanced coverage across all 5 narrative modes
    scene_chars: dict[str, int] = {s: 0 for s in SCENE_TYPES}
    ranked_by_scene: dict[str, list[tuple[Chapter, int, str, dict[str, float]]]] = {
        s: sorted(pool, key=lambda item: item[3][s], reverse=True)
        for s in SCENE_TYPES
    }

    total_collected = 0
    progress = True
    while progress and total_collected < target_total_chars:
        progress = False
        for scene in SCENE_TYPES:
            if total_collected >= target_total_chars:
                break
            if scene_chars[scene] >= per_scene_budget:
                continue
            for ch, w_idx, win_text, scores in ranked_by_scene[scene]:
                key = (ch.index, w_idx)
                if key in used_keys:
                    continue
                # Prevent over-sampling a single chapter when plenty of chapters exist
                if len(candidates) >= 10 and chapter_hits.get(ch.index, 0) >= 2:
                    continue
                used_keys.add(key)
                chapter_hits[ch.index] = chapter_hits.get(ch.index, 0) + 1
                c_len = count_cjk(win_text)
                selected.append(
                    SampledExcerpt(
                        excerpt_id=f"EX-{len(selected) + 1:03d}",
                        chapter_index=ch.index,
                        chapter_title=ch.title,
                        era=ch.era,
                        scene_type=scene,
                        scene_score=scores[scene],
                        char_count=c_len,
                        text=win_text,
                    )
                )
                scene_chars[scene] += c_len
                total_collected += c_len
                progress = True
                break

    selected.sort(key=lambda e: (e.scene_type, e.chapter_index))
    for i, ex in enumerate(selected, start=1):
        ex.excerpt_id = f"EX-{i:03d}"
    return selected
