"""Data models for long-form story planning, character stances, branching, canon ledger, and 4-chapter audits."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CharacterProfile:
    """Rich character biography and stance profile injected into dialogue writing."""

    name: str
    role: str  # 主角 | 核心对手 | 关键盟友 | 势力首领 ...
    faction: str
    core_desire: str  # 核心执念与利益诉求
    current_stance: str  # 当前立场与行动原则
    speech_style: str  # 说话腔调、句式偏好、口头习惯（不含原著禁词）
    bottom_line: str  # 绝对底线与触发逆鳞的条件
    secrets_known: list[str] = field(default_factory=list)  # 当前掌握的隐秘情报
    blindspots: list[str] = field(default_factory=list)  # 当前不知道的信息（防止信息差吃书）
    relationships: dict[str, str] = field(default_factory=dict)  # 对其他角色的真实态度与利益关系
    current_status: str = "正常"  # 伤势/位置/资源/心理状态
    bio_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CharacterProfile:
        return cls(
            name=str(data.get("name", "")).strip(),
            role=str(data.get("role", "角色")).strip(),
            faction=str(data.get("faction", "无所属")).strip(),
            core_desire=str(data.get("core_desire", "")).strip(),
            current_stance=str(data.get("current_stance", "")).strip(),
            speech_style=str(data.get("speech_style", "")).strip(),
            bottom_line=str(data.get("bottom_line", "")).strip(),
            secrets_known=[str(x) for x in data.get("secrets_known", [])],
            blindspots=[str(x) for x in data.get("blindspots", [])],
            relationships={str(k): str(v) for k, v in data.get("relationships", {}).items()},
            current_status=str(data.get("current_status", "正常")).strip(),
            bio_summary=str(data.get("bio_summary", "")).strip(),
        )


@dataclass
class PlotBranch:
    """One candidate story branch presented to the user before drafting a chapter."""

    option_id: str  # A | B | C
    title: str
    core_conflict: str
    stance_collision: str  # 哪些角色因何种立场正面交锋
    chapter_beats: list[str]
    short_term_cost: str
    long_term_ripple: str
    active_characters: list[str] = field(default_factory=list)
    recommended_scene: str = "dialogue_conflict"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlotBranch:
        return cls(
            option_id=str(data.get("option_id", "A")).strip().upper(),
            title=str(data.get("title", "")).strip(),
            core_conflict=str(data.get("core_conflict", "")).strip(),
            stance_collision=str(data.get("stance_collision", "")).strip(),
            chapter_beats=[str(x).strip() for x in data.get("chapter_beats", []) if str(x).strip()],
            short_term_cost=str(data.get("short_term_cost", "")).strip(),
            long_term_ripple=str(data.get("long_term_ripple", "")).strip(),
            active_characters=[str(x).strip() for x in data.get("active_characters", []) if str(x).strip()],
            recommended_scene=str(data.get("recommended_scene", "dialogue_conflict")).strip(),
        )


@dataclass
class ChapterBranchSet:
    """All candidate branches generated for a specific chapter plus user's picked decision."""

    chapter_num: int
    branches: list[PlotBranch]
    selected_option: str = ""  # A | B | C | CUSTOM
    custom_adjustment: str = ""
    locked_outline: str = ""
    locked_cast: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_num": self.chapter_num,
            "branches": [b.to_dict() for b in self.branches],
            "selected_option": self.selected_option,
            "custom_adjustment": self.custom_adjustment,
            "locked_outline": self.locked_outline,
            "locked_cast": list(self.locked_cast),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChapterBranchSet:
        return cls(
            chapter_num=int(data["chapter_num"]),
            branches=[PlotBranch.from_dict(b) for b in data.get("branches", [])],
            selected_option=str(data.get("selected_option", "")),
            custom_adjustment=str(data.get("custom_adjustment", "")),
            locked_outline=str(data.get("locked_outline", "")),
            locked_cast=[str(x) for x in data.get("locked_cast", [])],
        )


@dataclass
class CanonFact:
    """An immutable/tracked story fact used to prevent continuity errors (吃书)."""

    chapter_num: int
    category: str  # timeline | location | item | injury | secret | death | rule
    fact: str
    status: str = "active"  # active | superseded | resolved

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonFact:
        return cls(
            chapter_num=int(data.get("chapter_num", 0)),
            category=str(data.get("category", "rule")),
            fact=str(data.get("fact", "")).strip(),
            status=str(data.get("status", "active")),
        )


@dataclass
class ForeshadowHook:
    """Planted plot hook / foreshadowing tracked until paid off."""

    hook_id: str
    planted_chapter: int
    description: str
    status: str = "open"  # open | paid_off
    paid_off_chapter: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ForeshadowHook:
        return cls(
            hook_id=str(data.get("hook_id", "")),
            planted_chapter=int(data.get("planted_chapter", 0)),
            description=str(data.get("description", "")).strip(),
            status=str(data.get("status", "open")),
            paid_off_chapter=(
                int(data["paid_off_chapter"])
                if data.get("paid_off_chapter") is not None
                else None
            ),
        )


@dataclass
class ChapterSummaryRecord:
    """Committed chapter record in the rolling Canon Ledger."""

    chapter_num: int
    title: str
    summary: str
    timeline_marker: str
    ending_hook: str
    active_characters: list[str] = field(default_factory=list)
    file_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChapterSummaryRecord:
        return cls(
            chapter_num=int(data["chapter_num"]),
            title=str(data.get("title", f"第{data['chapter_num']}章")),
            summary=str(data.get("summary", "")).strip(),
            timeline_marker=str(data.get("timeline_marker", "")).strip(),
            ending_hook=str(data.get("ending_hook", "")).strip(),
            active_characters=[str(x) for x in data.get("active_characters", [])],
            file_path=str(data.get("file_path", "")),
        )


@dataclass
class CanonLedger:
    """Single source of truth for committed chapters, hard facts, and open hooks."""

    chapters: list[ChapterSummaryRecord] = field(default_factory=list)
    facts: list[CanonFact] = field(default_factory=list)
    hooks: list[ForeshadowHook] = field(default_factory=list)
    current_timeline: str = "开篇"
    last_rotated_after_chapter: int = 0
    last_audited_chapter: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapters": [c.to_dict() for c in self.chapters],
            "facts": [f.to_dict() for f in self.facts],
            "hooks": [h.to_dict() for h in self.hooks],
            "current_timeline": self.current_timeline,
            "last_rotated_after_chapter": self.last_rotated_after_chapter,
            "last_audited_chapter": self.last_audited_chapter,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonLedger:
        return cls(
            chapters=[ChapterSummaryRecord.from_dict(c) for c in data.get("chapters", [])],
            facts=[CanonFact.from_dict(f) for f in data.get("facts", [])],
            hooks=[ForeshadowHook.from_dict(h) for h in data.get("hooks", [])],
            current_timeline=str(data.get("current_timeline", "开篇")),
            last_rotated_after_chapter=int(data.get("last_rotated_after_chapter", 0)),
            last_audited_chapter=int(data.get("last_audited_chapter", 0)),
        )


@dataclass
class EditorIssue:
    """Single continuity, retcon, information-leak, or OOC issue caught by the 4-chapter editor audit."""

    issue_id: str
    severity: str  # critical | major | minor
    category: str  # continuity_retcon | info_leak | character_ooc | pacing_hook | style_drift
    chapter_num: int
    quote: str
    conflict_explanation: str
    fix_plan: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EditorIssue:
        return cls(
            issue_id=str(data.get("issue_id", "")),
            severity=str(data.get("severity", "major")).lower(),
            category=str(data.get("category", "continuity_retcon")),
            chapter_num=int(data.get("chapter_num", 0)),
            quote=str(data.get("quote", "")).strip(),
            conflict_explanation=str(data.get("conflict_explanation", "")).strip(),
            fix_plan=str(data.get("fix_plan", "")).strip(),
        )


@dataclass
class EditorAuditReport:
    """Senior editor audit report covering a 4-chapter arc."""

    chapter_start: int
    chapter_end: int
    overall_assessment: str
    issues: list[EditorIssue] = field(default_factory=list)
    canon_corrections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_start": self.chapter_start,
            "chapter_end": self.chapter_end,
            "overall_assessment": self.overall_assessment,
            "issues": [i.to_dict() for i in self.issues],
            "canon_corrections": list(self.canon_corrections),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EditorAuditReport:
        return cls(
            chapter_start=int(data["chapter_start"]),
            chapter_end=int(data["chapter_end"]),
            overall_assessment=str(data.get("overall_assessment", "")).strip(),
            issues=[EditorIssue.from_dict(i) for i in data.get("issues", [])],
            canon_corrections=[str(x) for x in data.get("canon_corrections", [])],
        )


@dataclass
class StoryProjectConfig:
    """Configuration for a new long-form story built on top of a StyleAssetPack."""

    title: str
    genre: str
    premise: str
    target_chapters: int = 40
    rotate_every: int = 4  # Recommend fresh Gemini chat every N chapters to prevent retcons
    audit_every: int = 4  # Trigger Senior Editor continuity audit every N chapters

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoryProjectConfig:
        return cls(
            title=str(data.get("title", "未命名新书")),
            genre=str(data.get("genre", "悬疑/群像")),
            premise=str(data.get("premise", "")),
            target_chapters=int(data.get("target_chapters", 40)),
            rotate_every=int(data.get("rotate_every", 4)),
            audit_every=int(data.get("audit_every", 4)),
        )
