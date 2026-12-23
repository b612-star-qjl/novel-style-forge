"""Core strongly-typed data models for StyleForge."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SCENE_TYPES: tuple[str, ...] = (
    "dialogue_conflict",
    "action_combat",
    "psychology",
    "atmosphere",
    "pacing_transition",
)

SCENE_LABELS_ZH: dict[str, str] = {
    "dialogue_conflict": "对话冲突与交锋",
    "action_combat": "动作打斗与紧张节奏",
    "psychology": "心理独白与情绪博弈",
    "atmosphere": "环境渲染与景物烘托",
    "pacing_transition": "日常推进与章节钩子",
}


@dataclass
class Chapter:
    """Single parsed chapter of a novel."""

    index: int
    title: str
    text: str
    char_count: int
    position_ratio: float = 0.0
    era: str = "middle"  # early | middle | late

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chapter:
        return cls(**data)


@dataclass
class StylometryMetrics:
    """Quantitative prose rhythm and lexical signature metrics."""

    total_chars: int
    cjk_chars: int
    paragraph_count: int
    sentence_count: int
    avg_sentence_len: float
    median_sentence_len: float
    std_sentence_len: float
    short_sentence_ratio: float  # <= 10 CJK/content chars
    long_sentence_ratio: float  # >= 35 chars
    avg_clause_len: float  # comma-separated clause length
    avg_paragraph_len: float
    single_sentence_para_ratio: float
    dialogue_ratio: float  # fraction of text inside quotes
    avg_dialogue_len: float
    exclamation_per_1k: float
    question_per_1k: float
    ellipsis_per_1k: float
    dash_per_1k: float
    top_sentence_starters: list[tuple[str, int]] = field(default_factory=list)
    top_function_markers: list[tuple[str, int]] = field(default_factory=list)
    top_four_char_idioms: list[tuple[str, int]] = field(default_factory=list)
    ai_cliche_baseline_per_10k: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["top_sentence_starters"] = [list(x) for x in self.top_sentence_starters]
        data["top_function_markers"] = [list(x) for x in self.top_function_markers]
        data["top_four_char_idioms"] = [list(x) for x in self.top_four_char_idioms]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StylometryMetrics:
        copied = dict(data)
        copied["top_sentence_starters"] = [
            (str(k), int(v)) for k, v in copied.get("top_sentence_starters", [])
        ]
        copied["top_function_markers"] = [
            (str(k), int(v)) for k, v in copied.get("top_function_markers", [])
        ]
        copied["top_four_char_idioms"] = [
            (str(k), int(v)) for k, v in copied.get("top_four_char_idioms", [])
        ]
        copied["ai_cliche_baseline_per_10k"] = {
            str(k): float(v)
            for k, v in copied.get("ai_cliche_baseline_per_10k", {}).items()
        }
        return cls(**copied)


@dataclass
class ArcSegmentStats:
    """Stylometry summary for one chronological arc segment of the novel."""

    era: str  # early | middle | late
    chapter_start: int
    chapter_end: int
    char_count: int
    metrics: StylometryMetrics

    def to_dict(self) -> dict[str, Any]:
        return {
            "era": self.era,
            "chapter_start": self.chapter_start,
            "chapter_end": self.chapter_end,
            "char_count": self.char_count,
            "metrics": self.metrics.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArcSegmentStats:
        return cls(
            era=data["era"],
            chapter_start=int(data["chapter_start"]),
            chapter_end=int(data["chapter_end"]),
            char_count=int(data["char_count"]),
            metrics=StylometryMetrics.from_dict(data["metrics"]),
        )


@dataclass
class ArcDriftReport:
    """Full-book stylometry and early-vs-mature stylistic drift diagnosis."""

    novel_title: str
    source_path: str
    chapter_count: int
    overall_metrics: StylometryMetrics
    mature_metrics: StylometryMetrics
    segments: list[ArcSegmentStats]
    drift_score: float  # 0-100, higher means larger shift from early to mature
    drift_notes: list[str]
    recommended_era: str = "mature"
    recommended_ratio_range: tuple[float, float] = (0.30, 0.95)

    def to_dict(self) -> dict[str, Any]:
        return {
            "novel_title": self.novel_title,
            "source_path": self.source_path,
            "chapter_count": self.chapter_count,
            "overall_metrics": self.overall_metrics.to_dict(),
            "mature_metrics": self.mature_metrics.to_dict(),
            "segments": [s.to_dict() for s in self.segments],
            "drift_score": self.drift_score,
            "drift_notes": list(self.drift_notes),
            "recommended_era": self.recommended_era,
            "recommended_ratio_range": list(self.recommended_ratio_range),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArcDriftReport:
        r = data.get("recommended_ratio_range", [0.30, 0.95])
        return cls(
            novel_title=data["novel_title"],
            source_path=data["source_path"],
            chapter_count=int(data["chapter_count"]),
            overall_metrics=StylometryMetrics.from_dict(data["overall_metrics"]),
            mature_metrics=StylometryMetrics.from_dict(data["mature_metrics"]),
            segments=[ArcSegmentStats.from_dict(s) for s in data["segments"]],
            drift_score=float(data["drift_score"]),
            drift_notes=list(data.get("drift_notes", [])),
            recommended_era=data.get("recommended_era", "mature"),
            recommended_ratio_range=(float(r[0]), float(r[1])),
        )


@dataclass
class EntityBlocklist:
    """Extracted source-novel proper nouns used to prevent cross-story IP bleeding."""

    character_names: list[tuple[str, int]] = field(default_factory=list)
    world_terms: list[tuple[str, int]] = field(default_factory=list)
    custom_blocked: list[str] = field(default_factory=list)
    allowlist: list[str] = field(default_factory=list)
    extraction_method: str = "heuristic"

    def all_blocked_terms(self) -> list[str]:
        allowed = set(self.allowlist)
        seen: set[str] = set()
        result: list[str] = []
        for term in (
            [t for t, _ in self.character_names]
            + [t for t, _ in self.world_terms]
            + list(self.custom_blocked)
        ):
            clean = term.strip()
            if len(clean) >= 2 and clean not in allowed and clean not in seen:
                seen.add(clean)
                result.append(clean)
        return result

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_names": [list(x) for x in self.character_names],
            "world_terms": [list(x) for x in self.world_terms],
            "custom_blocked": list(self.custom_blocked),
            "allowlist": list(self.allowlist),
            "extraction_method": self.extraction_method,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EntityBlocklist:
        return cls(
            character_names=[(str(k), int(v)) for k, v in data.get("character_names", [])],
            world_terms=[(str(k), int(v)) for k, v in data.get("world_terms", [])],
            custom_blocked=list(data.get("custom_blocked", [])),
            allowlist=list(data.get("allowlist", [])),
            extraction_method=str(data.get("extraction_method", "heuristic")),
        )


@dataclass
class SampledExcerpt:
    """High-signal representative passage sampled for Map extraction."""

    excerpt_id: str
    chapter_index: int
    chapter_title: str
    era: str
    scene_type: str
    scene_score: float
    char_count: int
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SampledExcerpt:
        return cls(**data)


@dataclass
class ExemplarPair:
    """Reverse-transformation few-shot exemplar: plain skeleton -> untouched styled prose."""

    id: str
    scene_type: str
    tension: str  # low | medium | high
    plain_skeleton: str
    original_passage: str
    craft_notes: str
    source_chapter: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExemplarPair:
        scene = data.get("scene_type", "pacing_transition")
        if scene not in SCENE_TYPES:
            scene = "pacing_transition"
        return cls(
            id=str(data.get("id", "")),
            scene_type=scene,
            tension=str(data.get("tension", "medium")),
            plain_skeleton=str(data.get("plain_skeleton", "")).strip(),
            original_passage=str(data.get("original_passage", "")).strip(),
            craft_notes=str(data.get("craft_notes", "")).strip(),
            source_chapter=str(data.get("source_chapter", "")).strip(),
            tags=[str(t) for t in data.get("tags", [])],
        )


@dataclass
class StyleAssetPack:
    """Portable style asset pack consumable by both Gemini Gems/Web and Gemini API + RAG."""

    style_name: str
    source_novel_title: str
    target_era: str
    style_bible_markdown: str
    target_metrics: StylometryMetrics
    exemplars: list[ExemplarPair]
    entity_blocklist: EntityBlocklist
    map_observations: list[str] = field(default_factory=list)
    anti_ai_rules: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "style_name": self.style_name,
            "source_novel_title": self.source_novel_title,
            "target_era": self.target_era,
            "style_bible_markdown": self.style_bible_markdown,
            "target_metrics": self.target_metrics.to_dict(),
            "exemplars": [e.to_dict() for e in self.exemplars],
            "entity_blocklist": self.entity_blocklist.to_dict(),
            "map_observations": list(self.map_observations),
            "anti_ai_rules": list(self.anti_ai_rules),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyleAssetPack:
        return cls(
            style_name=str(data.get("style_name", "目标文风")),
            source_novel_title=str(data.get("source_novel_title", "")),
            target_era=str(data.get("target_era", "mature")),
            style_bible_markdown=str(data.get("style_bible_markdown", "")),
            target_metrics=StylometryMetrics.from_dict(data["target_metrics"]),
            exemplars=[ExemplarPair.from_dict(e) for e in data.get("exemplars", [])],
            entity_blocklist=EntityBlocklist.from_dict(data["entity_blocklist"]),
            map_observations=[str(x) for x in data.get("map_observations", [])],
            anti_ai_rules=[str(x) for x in data.get("anti_ai_rules", [])],
        )


@dataclass
class MetricDeviation:
    """Comparison of one generated metric against the target baseline."""

    name: str
    label_zh: str
    target: float
    actual: float
    delta: float
    tolerance: float
    severity: str  # ok | warn | high
    guidance: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EntityLeakHit:
    """Source-novel proper noun accidentally leaked into a newly generated story."""

    term: str
    count: int
    snippets: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AiClicheHit:
    """Common Chinese LLM prose cliché detected in generated text."""

    pattern_name: str
    count: int
    actual_per_10k: float
    source_baseline_per_10k: float
    snippets: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvaluationReport:
    """Complete offline quality gate report for a generated chapter."""

    overall_score: float  # 0 - 100
    rhythm_score: float  # 0 - 50
    anti_bleed_score: float  # 0 - 25
    anti_ai_score: float  # 0 - 25
    passed: bool
    threshold: float
    generated_metrics: StylometryMetrics
    deviations: list[MetricDeviation]
    entity_leaks: list[EntityLeakHit]
    ai_cliches: list[AiClicheHit]
    revision_instructions: list[str]
    llm_judge_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_score": self.overall_score,
            "rhythm_score": self.rhythm_score,
            "anti_bleed_score": self.anti_bleed_score,
            "anti_ai_score": self.anti_ai_score,
            "passed": self.passed,
            "threshold": self.threshold,
            "generated_metrics": self.generated_metrics.to_dict(),
            "deviations": [d.to_dict() for d in self.deviations],
            "entity_leaks": [e.to_dict() for e in self.entity_leaks],
            "ai_cliches": [c.to_dict() for c in self.ai_cliches],
            "revision_instructions": list(self.revision_instructions),
            "llm_judge_notes": self.llm_judge_notes,
        }
