"""Module 2: Three-tier Outline (Master -> Volume -> Chapter Scenes), Overdue Foreshadowing Board, and Dual-Track Timeline."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from styleforge.importer import extract_json_objects
from styleforge.story_engine import load_canon_ledger, save_canon_ledger
from styleforge.story_models import ForeshadowHook


@dataclass
class SceneNode:
    """One concrete scene inside a chapter outline (3-5 scenes per chapter)."""

    scene_id: str
    title: str
    location: str
    characters: list[str]
    core_conflict: str
    info_reveal: str
    target_words: int = 600

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SceneNode:
        return cls(
            scene_id=str(data.get("scene_id", "S1")),
            title=str(data.get("title", "")).strip(),
            location=str(data.get("location", "")).strip(),
            characters=[str(x).strip() for x in data.get("characters", []) if str(x).strip()],
            core_conflict=str(data.get("core_conflict", "")).strip(),
            info_reveal=str(data.get("info_reveal", "")).strip(),
            target_words=int(data.get("target_words", 600)),
        )


@dataclass
class ChapterScenePlan:
    """Layer 3: Chapter goal broken down into 3-5 concrete SceneNodes."""

    chapter_num: int
    chapter_goal: str
    scenes: list[SceneNode] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_num": self.chapter_num,
            "chapter_goal": self.chapter_goal,
            "scenes": [s.to_dict() for s in self.scenes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChapterScenePlan:
        return cls(
            chapter_num=int(data["chapter_num"]),
            chapter_goal=str(data.get("chapter_goal", "")).strip(),
            scenes=[SceneNode.from_dict(s) for s in data.get("scenes", [])],
        )


@dataclass
class VolumePlan:
    """Layer 2: Volume arc (起承转合), word count budget, and rolling volume summary."""

    volume_num: int
    title: str
    chapter_start: int
    chapter_end: int
    target_words: int = 100000
    arc_structure: str = ""  # 起/承/转/合
    volume_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VolumePlan:
        return cls(**data)


@dataclass
class TimelineEntry:
    """Dual-track timeline mapping real chapter number <-> in-story chronological time."""

    chapter_num: int
    in_story_time: str  # e.g., "开篇第3天·子时"
    location: str
    key_event: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimelineEntry:
        return cls(**data)


@dataclass
class TrackedHook:
    """Foreshadowing board entry with planned payoff chapter for overdue reminders."""

    hook_id: str
    planted_chapter: int
    summary: str
    planned_payoff_chapter: int | None = None
    status: str = "open"  # open | paid_off
    paid_off_chapter: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrackedHook:
        return cls(
            hook_id=str(data["hook_id"]),
            planted_chapter=int(data["planted_chapter"]),
            summary=str(data["summary"]),
            planned_payoff_chapter=(
                int(data["planned_payoff_chapter"])
                if data.get("planned_payoff_chapter") is not None
                else None
            ),
            status=str(data.get("status", "open")),
            paid_off_chapter=(
                int(data["paid_off_chapter"])
                if data.get("paid_off_chapter") is not None
                else None
            ),
        )


@dataclass
class ThreeTierOutline:
    """Complete 3-tier outline + Foreshadowing Board + Dual-Track Timeline."""

    title: str = "未命名新书"
    golden_finger: str = ""  # 核心卖点/金手指
    dopamine_loop: str = ""  # 爽点循环设计
    main_goal: str = ""
    total_target_words: int = 1000000
    volumes: list[VolumePlan] = field(default_factory=list)
    chapter_plans: list[ChapterScenePlan] = field(default_factory=list)
    hooks: list[TrackedHook] = field(default_factory=list)
    timeline: list[TimelineEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "golden_finger": self.golden_finger,
            "dopamine_loop": self.dopamine_loop,
            "main_goal": self.main_goal,
            "total_target_words": self.total_target_words,
            "volumes": [v.to_dict() for v in self.volumes],
            "chapter_plans": [c.to_dict() for c in self.chapter_plans],
            "hooks": [h.to_dict() for h in self.hooks],
            "timeline": [t.to_dict() for t in self.timeline],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ThreeTierOutline:
        return cls(
            title=str(data.get("title", "未命名新书")),
            golden_finger=str(data.get("golden_finger", "")),
            dopamine_loop=str(data.get("dopamine_loop", "")),
            main_goal=str(data.get("main_goal", "")),
            total_target_words=int(data.get("total_target_words", 1000000)),
            volumes=[VolumePlan.from_dict(v) for v in data.get("volumes", [])],
            chapter_plans=[ChapterScenePlan.from_dict(c) for c in data.get("chapter_plans", [])],
            hooks=[TrackedHook.from_dict(h) for h in data.get("hooks", [])],
            timeline=[TimelineEntry.from_dict(t) for t in data.get("timeline", [])],
        )


def _outline_path(workspace: Path) -> Path:
    return workspace / "story" / "outline_tree.json"


def load_outline_tree(workspace: Path) -> ThreeTierOutline:
    p = _outline_path(workspace)
    if p.exists():
        return ThreeTierOutline.from_dict(json.loads(p.read_text(encoding="utf-8")))
    return ThreeTierOutline()


def save_outline_tree(workspace: Path, tree: ThreeTierOutline) -> Path:
    p = _outline_path(workspace)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(tree.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (p.parent / "outline_tree.md").write_text(format_outline_markdown(tree), encoding="utf-8")
    return p


def build_chapter_scene_plan_prompt(
    chapter_num: int,
    chapter_goal: str,
    wiki_context: str = "",
    scene_count: int = 4,
) -> str:
    """Build prompt to break a chapter goal into 3-5 executable SceneNodes."""
    ctx = f"\n## 相关设定与前文上下文\n{wiki_context}\n" if wiki_context.strip() else ""
    return f"""# 任务：第 {chapter_num} 章章纲/细纲拆解（拆分为 {scene_count} 个具体场景 Scene）

请根据作者给出的本章核心目标，将其拆解为 **{scene_count}** 个紧扣节奏的具体场景（Scene），明确标注每个场景的地点、出场人物、核心冲突、信息揭露点与建议字数，方便作者逐个场景选中扩写。

- **本章要达成的核心目标**：{chapter_goal}
{ctx}
请只输出一个标准 `json` 代码块：

```json
{{
  "chapter_num": {chapter_num},
  "chapter_goal": "{chapter_goal}",
  "scenes": [
    {{
      "scene_id": "S1",
      "title": "场景1简短标题",
      "location": "具体地点",
      "characters": ["角色A", "角色B"],
      "core_conflict": "本场戏的核心矛盾或悬念钩子",
      "info_reveal": "本场戏向读者或角色揭露的关键信息",
      "target_words": 600
    }}
  ]
}}
```
"""


def import_chapter_scene_plan(
    workspace: Path,
    chapter_num: int,
    reply_text: str,
) -> ChapterScenePlan:
    """Parse and persist Gemini's SceneNode breakdown for Chapter N."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError("无法从章纲细纲回复中解析出合法 JSON。")
    plan = ChapterScenePlan.from_dict(objs[0])
    plan.chapter_num = chapter_num

    tree = load_outline_tree(workspace)
    tree.chapter_plans = [c for c in tree.chapter_plans if c.chapter_num != chapter_num]
    tree.chapter_plans.append(plan)
    tree.chapter_plans.sort(key=lambda c: c.chapter_num)
    save_outline_tree(workspace, tree)
    return plan


def add_tracked_hook(
    workspace: Path,
    planted_chapter: int,
    summary: str,
    planned_payoff_chapter: int | None = None,
    hook_id: str | None = None,
) -> TrackedHook:
    tree = load_outline_tree(workspace)
    hid = hook_id or f"HK-{planted_chapter:03d}-{len(tree.hooks) + 1:02d}"
    hook = TrackedHook(
        hook_id=hid,
        planted_chapter=planted_chapter,
        summary=summary,
        planned_payoff_chapter=planned_payoff_chapter,
        status="open",
    )
    tree.hooks.append(hook)
    save_outline_tree(workspace, tree)

    # Also mirror into CanonLedger so 4-chapter audits see it
    ledger = load_canon_ledger(workspace)
    if all(h.hook_id != hid for h in ledger.hooks):
        ledger.hooks.append(
            ForeshadowHook(hook_id=hid, planted_chapter=planted_chapter, description=summary, status="open")
        )
        save_canon_ledger(workspace, ledger)
    return hook


def resolve_tracked_hook(workspace: Path, hook_id: str, paid_off_chapter: int) -> bool:
    tree = load_outline_tree(workspace)
    found = False
    for h in tree.hooks:
        if h.hook_id == hook_id:
            h.status = "paid_off"
            h.paid_off_chapter = paid_off_chapter
            found = True
    if found:
        save_outline_tree(workspace, tree)
        ledger = load_canon_ledger(workspace)
        for lh in ledger.hooks:
            if lh.hook_id == hook_id:
                lh.status = "paid_off"
                lh.paid_off_chapter = paid_off_chapter
        save_canon_ledger(workspace, ledger)
    return found


def get_overdue_hooks(
    workspace: Path,
    current_chapter: int,
    stale_after_chapters: int = 8,
) -> list[TrackedHook]:
    """Return open hooks that are past their planned payoff chapter or unaddressed for too long."""
    tree = load_outline_tree(workspace)
    overdue: list[TrackedHook] = []
    for h in tree.hooks:
        if h.status != "open":
            continue
        if h.planned_payoff_chapter is not None and current_chapter >= h.planned_payoff_chapter:
            overdue.append(h)
        elif (current_chapter - h.planted_chapter) >= stale_after_chapters:
            overdue.append(h)
    return overdue


def add_timeline_entry(
    workspace: Path,
    chapter_num: int,
    in_story_time: str,
    location: str,
    key_event: str,
) -> TimelineEntry:
    tree = load_outline_tree(workspace)
    entry = TimelineEntry(
        chapter_num=chapter_num,
        in_story_time=in_story_time,
        location=location,
        key_event=key_event,
    )
    tree.timeline.append(entry)
    tree.timeline.sort(key=lambda t: t.chapter_num)
    save_outline_tree(workspace, tree)
    return entry


def get_volume_summary_for_chapter(workspace: Path, chapter_num: int) -> str:
    tree = load_outline_tree(workspace)
    for vol in tree.volumes:
        if vol.chapter_start <= chapter_num <= vol.chapter_end:
            return f"第{vol.volume_num}卷《{vol.title}》（第{vol.chapter_start}~{vol.chapter_end}章）：{vol.volume_summary or vol.arc_structure}"
    return ""


def format_outline_markdown(tree: ThreeTierOutline) -> str:
    lines = [
        f"# 《{tree.title}》三层大纲、伏笔板与双线时间轴",
        "",
        "## 第一层：全书总纲与核心卖点",
        f"- **核心卖点 / 金手指**：{tree.golden_finger or '待填写'}",
        f"- **爽点循环机制**：{tree.dopamine_loop or '待填写'}",
        f"- **终局主线目标**：{tree.main_goal or '待填写'}",
        f"- **全书目标体量**：{tree.total_target_words:,} 字",
        "",
    ]

    if tree.volumes:
        lines.append("## 第二层：分卷规划")
        for v in tree.volumes:
            lines.append(
                f"- **第{v.volume_num}卷《{v.title}》**（第{v.chapter_start}~{v.chapter_end}章，约 {v.target_words:,} 字）：{v.arc_structure}"
            )
            if v.volume_summary:
                lines.append(f"  - 卷内核心进度摘要：{v.volume_summary}")
        lines.append("")

    if tree.chapter_plans:
        lines.append("## 第三层：章纲与细纲（Scene 拆解）")
        for cp in tree.chapter_plans:
            lines.append(f"### 第 {cp.chapter_num} 章（目标：{cp.chapter_goal}）")
            for s in cp.scenes:
                lines.append(
                    f"- **[{s.scene_id}] {s.title}**（地点：{s.location} | 人物：{'、'.join(s.characters)} | ~{s.target_words}字）："
                    f"冲突={s.core_conflict}；揭露={s.info_reveal}"
                )
            lines.append("")

    if tree.hooks:
        lines.extend(
            [
                "## 伏笔板",
                "| 编号 | 埋坑章 | 计划回收章 | 状态 | 内容摘要 |",
                "| :--- | ---: | ---: | :---: | :--- |",
            ]
        )
        for h in tree.hooks:
            plan_ch = str(h.planned_payoff_chapter) if h.planned_payoff_chapter else "-"
            st = "✅ 已回收" if h.status == "paid_off" else "⏳ 未回收"
            lines.append(f"| {h.hook_id} | 第{h.planted_chapter}章 | {plan_ch} | {st} | {h.summary} |")
        lines.append("")

    if tree.timeline:
        lines.extend(
            [
                "## 双线时间轴（现实章节号 ↔ 剧情内时间）",
                "| 现实章节 | 剧情内时间 | 地点 | 核心事件 |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for t in tree.timeline:
            lines.append(f"| 第{t.chapter_num}章 | {t.in_story_time} | {t.location} | {t.key_event} |")
        lines.append("")

    return "\n".join(lines).strip() + "\n"
