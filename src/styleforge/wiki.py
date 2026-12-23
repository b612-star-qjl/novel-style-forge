"""Module 1: Structured Worldbuilding Wiki DB, Pending State Confirmation Queue, and On-Demand Context Recall."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from styleforge.importer import extract_json_objects
from styleforge.story_engine import load_canon_ledger, load_characters, save_canon_ledger, save_characters
from styleforge.story_models import CanonFact, CharacterProfile, ForeshadowHook


@dataclass
class WikiCharacterCard:
    """Web-novel Wiki Character Card with aliases, appearance, tier, catchphrases, injuries, and stances."""

    name: str
    aliases: list[str] = field(default_factory=list)
    appearance_tags: list[str] = field(default_factory=list)
    personality: str = ""
    catchphrases: list[str] = field(default_factory=list)
    power_tier: str = ""
    core_desire: str = ""
    current_stance: str = ""
    speech_style: str = ""
    relation_to_protagonist: str = ""
    life_status: str = "存活"  # 存活 | 受伤 | 失踪 | 死亡
    injuries: list[str] = field(default_factory=list)
    current_location: str = ""
    secrets_known: list[str] = field(default_factory=list)
    blindspots: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WikiCharacterCard:
        return cls(
            name=str(data.get("name", "")).strip(),
            aliases=[str(x) for x in data.get("aliases", [])],
            appearance_tags=[str(x) for x in data.get("appearance_tags", [])],
            personality=str(data.get("personality", "")),
            catchphrases=[str(x) for x in data.get("catchphrases", [])],
            power_tier=str(data.get("power_tier", "")),
            core_desire=str(data.get("core_desire", "")),
            current_stance=str(data.get("current_stance", "")),
            speech_style=str(data.get("speech_style", "")),
            relation_to_protagonist=str(data.get("relation_to_protagonist", "")),
            life_status=str(data.get("life_status", "存活")),
            injuries=[str(x) for x in data.get("injuries", [])],
            current_location=str(data.get("current_location", "")),
            secrets_known=[str(x) for x in data.get("secrets_known", [])],
            blindspots=[str(x) for x in data.get("blindspots", [])],
        )


@dataclass
class PowerSystemCard:
    """Power tiers, skills/techniques with costs, and currency conversion rates."""

    system_name: str = "核心体系"
    tiers: list[str] = field(default_factory=list)
    skills: list[dict[str, str]] = field(default_factory=list)  # {name, effect, cost}
    currency_rates: list[str] = field(default_factory=list)  # e.g. "1上品灵石 = 100中品灵石"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PowerSystemCard:
        return cls(
            system_name=str(data.get("system_name", "核心体系")),
            tiers=[str(x) for x in data.get("tiers", [])],
            skills=[dict(x) for x in data.get("skills", [])],
            currency_rates=[str(x) for x in data.get("currency_rates", [])],
        )


@dataclass
class ItemCard:
    """Tracked artifact, weapon, consumable, or key prop with ownership and durability."""

    name: str
    category: str = "道具/法宝"
    effect: str = ""
    cost: str = ""
    owner: str = ""
    quantity: int = 1
    durability_status: str = "完好"  # 完好 | 损耗 | 已消耗 | 遗失

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ItemCard:
        return cls(
            name=str(data.get("name", "")).strip(),
            category=str(data.get("category", "道具/法宝")),
            effect=str(data.get("effect", "")),
            cost=str(data.get("cost", "")),
            owner=str(data.get("owner", "")),
            quantity=int(data.get("quantity", 1)),
            durability_status=str(data.get("durability_status", "完好")),
        )


@dataclass
class FactionCard:
    """Faction/clan/organization entry with relations."""

    name: str
    alignment: str = "中立"
    leader: str = ""
    headquarters: str = ""
    resources: str = ""
    relations: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FactionCard:
        return cls(
            name=str(data.get("name", "")).strip(),
            alignment=str(data.get("alignment", "中立")),
            leader=str(data.get("leader", "")),
            headquarters=str(data.get("headquarters", "")),
            resources=str(data.get("resources", "")),
            relations={str(k): str(v) for k, v in data.get("relations", {}).items()},
        )


@dataclass
class LocationCard:
    """Location entry with travel times (in hours) to other locations to prevent teleportation bugs."""

    name: str
    region: str = ""
    description: str = ""
    travel_times_hours: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LocationCard:
        return cls(
            name=str(data.get("name", "")).strip(),
            region=str(data.get("region", "")),
            description=str(data.get("description", "")),
            travel_times_hours={
                str(k): float(v) for k, v in data.get("travel_times_hours", {}).items()
            },
        )


@dataclass
class PendingStateChange:
    """A proposed post-chapter state change waiting for the author's 1-click confirmation."""

    change_id: str
    chapter_num: int
    change_type: str  # character_update | item_update | relation_update | fact_add | hook_add
    target: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"  # pending | confirmed | rejected

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PendingStateChange:
        return cls(
            change_id=str(data["change_id"]),
            chapter_num=int(data["chapter_num"]),
            change_type=str(data["change_type"]),
            target=str(data.get("target", "")),
            summary=str(data.get("summary", "")),
            payload=dict(data.get("payload", {})),
            status=str(data.get("status", "pending")),
        )


@dataclass
class WikiDatabase:
    """Complete structured Worldbuilding Wiki DB."""

    characters: list[WikiCharacterCard] = field(default_factory=list)
    power_system: PowerSystemCard = field(default_factory=PowerSystemCard)
    items: list[ItemCard] = field(default_factory=list)
    factions: list[FactionCard] = field(default_factory=list)
    locations: list[LocationCard] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "characters": [c.to_dict() for c in self.characters],
            "power_system": self.power_system.to_dict(),
            "items": [i.to_dict() for i in self.items],
            "factions": [f.to_dict() for f in self.factions],
            "locations": [loc.to_dict() for loc in self.locations],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WikiDatabase:
        return cls(
            characters=[WikiCharacterCard.from_dict(x) for x in data.get("characters", [])],
            power_system=PowerSystemCard.from_dict(data.get("power_system", {})),
            items=[ItemCard.from_dict(x) for x in data.get("items", [])],
            factions=[FactionCard.from_dict(x) for x in data.get("factions", [])],
            locations=[LocationCard.from_dict(x) for x in data.get("locations", [])],
        )


def _wiki_path(workspace: Path) -> Path:
    return workspace / "story" / "wiki_db.json"


def _pending_path(workspace: Path) -> Path:
    return workspace / "story" / "pending_updates.json"


def load_wiki_db(workspace: Path) -> WikiDatabase:
    path = _wiki_path(workspace)
    if path.exists():
        return WikiDatabase.from_dict(json.loads(path.read_text(encoding="utf-8")))
    # Auto-seed characters from story/characters.json if present
    db = WikiDatabase()
    for prof in load_characters(workspace):
        db.characters.append(
            WikiCharacterCard(
                name=prof.name,
                personality=prof.bio_summary[:80],
                core_desire=prof.core_desire,
                current_stance=prof.current_stance,
                speech_style=prof.speech_style,
                secrets_known=list(prof.secrets_known),
                blindspots=list(prof.blindspots),
            )
        )
    return db


def save_wiki_db(workspace: Path, db: WikiDatabase) -> Path:
    path = _wiki_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(db.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (path.parent / "wiki_db.md").write_text(format_wiki_markdown(db), encoding="utf-8")
    return path


def upsert_character_card(workspace: Path, card: WikiCharacterCard) -> WikiDatabase:
    db = load_wiki_db(workspace)
    db.characters = [c for c in db.characters if c.name != card.name]
    db.characters.append(card)
    save_wiki_db(workspace, db)
    return db


def upsert_item_card(workspace: Path, card: ItemCard) -> WikiDatabase:
    db = load_wiki_db(workspace)
    db.items = [i for i in db.items if i.name != card.name]
    db.items.append(card)
    save_wiki_db(workspace, db)
    return db


def upsert_faction_card(workspace: Path, card: FactionCard) -> WikiDatabase:
    db = load_wiki_db(workspace)
    db.factions = [f for f in db.factions if f.name != card.name]
    db.factions.append(card)
    save_wiki_db(workspace, db)
    return db


def upsert_location_card(workspace: Path, card: LocationCard) -> WikiDatabase:
    db = load_wiki_db(workspace)
    db.locations = [loc for loc in db.locations if loc.name != card.name]
    db.locations.append(card)
    save_wiki_db(workspace, db)
    return db


def format_wiki_markdown(db: WikiDatabase) -> str:
    lines = ["# 结构化世界观与设定库（Wiki 词条总览）", ""]

    if db.power_system.tiers or db.power_system.skills or db.power_system.currency_rates:
        ps = db.power_system
        lines.append(f"## 力量体系与货币：{ps.system_name}")
        if ps.tiers:
            lines.append(f"- **境界等级**：{' → '.join(ps.tiers)}")
        if ps.currency_rates:
            lines.append(f"- **货币换算**：{'；'.join(ps.currency_rates)}")
        for sk in ps.skills:
            lines.append(f"- **功法/技能 `{sk.get('name', '')}`**：效果={sk.get('effect', '')} | 代价={sk.get('cost', '')}")
        lines.append("")

    if db.characters:
        lines.append("## 角色卡")
        for c in db.characters:
            alias = f"（别名：{'/'.join(c.aliases)}）" if c.aliases else ""
            inj = f" | 伤势：{'、'.join(c.injuries)}" if c.injuries else ""
            lines.extend(
                [
                    f"### {c.name}{alias} — [{c.life_status}] {c.power_tier}",
                    f"- 外貌标签：{'、'.join(c.appearance_tags) or '无'} | 性格底色：{c.personality or '无'}",
                    f"- 口头禅：{' / '.join(c.catchphrases) or '无'} | 说话腔调：{c.speech_style or '无'}",
                    f"- 核心动机：{c.core_desire} | 当前立场：{c.current_stance} | 与主角关系：{c.relation_to_protagonist}",
                    f"- 当前位置：{c.current_location or '未知'}{inj}",
                    "",
                ]
            )

    if db.items:
        lines.append("## 道具/法宝/装备库")
        for it in db.items:
            lines.append(
                f"- **{it.name}**（{it.category} | 归属：{it.owner or '无主'} | 数量：{it.quantity} | 状态：{it.durability_status}）："
                f"效果={it.effect}；代价={it.cost}"
            )
        lines.append("")

    if db.factions:
        lines.append("## 势力图谱")
        for fa in db.factions:
            rels = "；".join(f"与{k}:{v}" for k, v in fa.relations.items()) or "无"
            lines.append(
                f"- **{fa.name}**（{fa.alignment} | 首领：{fa.leader} | 驻地：{fa.headquarters}）：资源={fa.resources}；关系={rels}"
            )
        lines.append("")

    if db.locations:
        lines.append("## 地理图谱与移动耗时")
        for loc in db.locations:
            travels = "、".join(f"至{k}约{v:g}小时" for k, v in loc.travel_times_hours.items()) or "未标注"
            lines.append(f"- **{loc.name}**（{loc.region}）：{loc.description} | 移动耗时：{travels}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def build_state_diff_extraction_prompt(
    workspace: Path,
    chapter_num: int,
    chapter_text: str,
) -> str:
    """Build a post-chapter prompt instructing Gemini to propose structured state changes for author confirmation."""
    db = load_wiki_db(workspace)
    char_list = "、".join(c.name for c in db.characters) or "（自动识别）"
    item_list = "、".join(f"{i.name}(数量:{i.quantity},状态:{i.durability_status})" for i in db.items) or "（无）"

    return f"""# 任务：第 {chapter_num} 章动态状态变更提取（生成待作者一键确认清单）

请通读第 {chapter_num} 章正文，精准抽取本章发生的**全部状态变化**（境界突破、新增伤势/痊愈、道具消耗/易主、位置移动、人物结仇/结盟、新增硬性事实或伏笔），不要遗漏任何会导致后文“吃书”的细节！

- 现有角色：{char_list}
- 现有道具：{item_list}

请只输出一个标准 `json` 代码块：

```json
{{
  "chapter_num": {chapter_num},
  "proposed_changes": [
    {{
      "change_type": "character_update",
      "target": "角色名",
      "summary": "简明变更说明（如：主角突破至筑基中期，右手骨折）",
      "payload": {{
        "power_tier": "筑基中期",
        "life_status": "受伤",
        "add_injuries": ["右手骨折"],
        "heal_injuries": [],
        "current_location": "新地点",
        "relation_to_protagonist": "与主角结仇",
        "newly_learned_secrets": []
      }}
    }},
    {{
      "change_type": "item_update",
      "target": "保命符",
      "summary": "消耗了一张保命符",
      "payload": {{
        "quantity_delta": -1,
        "durability_status": "已消耗",
        "owner": "主角"
      }}
    }},
    {{
      "change_type": "fact_add",
      "target": "世界事实",
      "summary": "必须记住的新既定事实",
      "payload": {{"category": "rule", "fact": "具体事实描述"}}
    }}
  ]
}}
```

---

## 第 {chapter_num} 章正文
{chapter_text.strip()}
"""


def load_pending_updates(workspace: Path) -> list[PendingStateChange]:
    p = _pending_path(workspace)
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [PendingStateChange.from_dict(x) for x in raw]


def save_pending_updates(workspace: Path, changes: list[PendingStateChange]) -> Path:
    p = _pending_path(workspace)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps([c.to_dict() for c in changes], ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def stage_pending_updates_from_reply(
    workspace: Path,
    chapter_num: int,
    reply_text: str,
) -> list[PendingStateChange]:
    """Parse Gemini's state-diff JSON and queue items for author review/confirmation."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError("无法从状态变更提取回复中解析出合法 JSON。")

    existing = load_pending_updates(workspace)
    staged: list[PendingStateChange] = []
    idx_base = len(existing)
    for obj in objs:
        for i, item in enumerate(obj.get("proposed_changes", []), start=1):
            if not isinstance(item, dict):
                continue
            chg = PendingStateChange(
                change_id=f"CHG-{chapter_num:03d}-{idx_base + i:02d}",
                chapter_num=chapter_num,
                change_type=str(item.get("change_type", "fact_add")),
                target=str(item.get("target", "")).strip(),
                summary=str(item.get("summary", "")).strip(),
                payload=dict(item.get("payload", {})),
                status="pending",
            )
            staged.append(chg)

    save_pending_updates(workspace, existing + staged)
    return staged


def confirm_pending_updates(
    workspace: Path,
    accept_ids: list[str] | None = None,
    reject_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Author 1-click confirmation: apply accepted state changes atomically to Wiki DB + Canon Ledger."""
    pending_list = load_pending_updates(workspace)
    db = load_wiki_db(workspace)
    ledger = load_canon_ledger(workspace)
    story_chars = load_characters(workspace)
    story_char_map = {c.name: c for c in story_chars}

    reject_set = set(reject_ids or [])
    accept_set = set(accept_ids) if accept_ids is not None else None

    applied: list[str] = []
    rejected: list[str] = []

    for chg in pending_list:
        if chg.status != "pending":
            continue
        if chg.change_id in reject_set:
            chg.status = "rejected"
            rejected.append(chg.change_id)
            continue
        if accept_set is not None and chg.change_id not in accept_set:
            continue

        pl = chg.payload
        if chg.change_type == "character_update":
            card = next((c for c in db.characters if c.name == chg.target), None)
            if card is None:
                card = WikiCharacterCard(name=chg.target)
                db.characters.append(card)
            if pl.get("power_tier"):
                card.power_tier = str(pl["power_tier"])
            if pl.get("life_status"):
                card.life_status = str(pl["life_status"])
            if pl.get("current_location"):
                card.current_location = str(pl["current_location"])
            if pl.get("relation_to_protagonist"):
                card.relation_to_protagonist = str(pl["relation_to_protagonist"])
            if pl.get("current_stance"):
                card.current_stance = str(pl["current_stance"])
            for inj in pl.get("add_injuries", []):
                if str(inj) and str(inj) not in card.injuries:
                    card.injuries.append(str(inj))
            for healed in pl.get("heal_injuries", []):
                card.injuries = [x for x in card.injuries if str(healed) not in x]
            for sec in pl.get("newly_learned_secrets", []):
                s = str(sec)
                if s and s not in card.secrets_known:
                    card.secrets_known.append(s)
                card.blindspots = [b for b in card.blindspots if s not in b and b not in s]

            # Sync back into CharacterProfile if present
            if chg.target in story_char_map:
                prof = story_char_map[chg.target]
                if pl.get("current_stance"):
                    prof.current_stance = str(pl["current_stance"])
                if card.injuries:
                    prof.current_status = f"{card.life_status}（{'、'.join(card.injuries)}）@{card.current_location}"
                elif card.current_location:
                    prof.current_status = f"{card.life_status}@{card.current_location}"

        elif chg.change_type == "item_update":
            item = next((i for i in db.items if i.name == chg.target), None)
            if item is None:
                item = ItemCard(name=chg.target)
                db.items.append(item)
            if "quantity_delta" in pl:
                item.quantity = max(0, item.quantity + int(pl["quantity_delta"]))
            if pl.get("durability_status"):
                item.durability_status = str(pl["durability_status"])
            elif item.quantity == 0:
                item.durability_status = "已消耗"
            if pl.get("owner"):
                item.owner = str(pl["owner"])

        elif chg.change_type == "fact_add":
            fact_text = str(pl.get("fact") or chg.summary).strip()
            if fact_text:
                ledger.facts.append(
                    CanonFact(
                        chapter_num=chg.chapter_num,
                        category=str(pl.get("category", "rule")),
                        fact=fact_text,
                        status="active",
                    )
                )

        elif chg.change_type == "hook_add":
            desc = str(pl.get("description") or chg.summary).strip()
            if desc:
                ledger.hooks.append(
                    ForeshadowHook(
                        hook_id=str(pl.get("hook_id", f"H{chg.chapter_num:02d}-{len(ledger.hooks)+1}")),
                        planted_chapter=chg.chapter_num,
                        description=desc,
                        status="open",
                    )
                )

        chg.status = "confirmed"
        applied.append(chg.change_id)

    save_wiki_db(workspace, db)
    save_canon_ledger(workspace, ledger)
    if story_chars:
        save_characters(workspace, story_chars)
    save_pending_updates(workspace, pending_list)

    return {"applied": applied, "rejected": rejected}


def recall_relevant_wiki(
    workspace: Path,
    query_text: str,
    recent_chapters: int = 3,
    volume_summary: str = "",
) -> dict[str, Any]:
    """On-demand context recall: inject ONLY Wiki cards mentioned in the chapter outline/draft + sliding window summary."""
    db = load_wiki_db(workspace)
    ledger = load_canon_ledger(workspace)

    matched_chars: list[WikiCharacterCard] = []
    for c in db.characters:
        keys = [c.name] + list(c.aliases)
        if any(k and k in query_text for k in keys):
            matched_chars.append(c)

    matched_items: list[ItemCard] = []
    matched_char_names = {c.name for c in matched_chars}
    for it in db.items:
        if (it.name and it.name in query_text) or (it.owner and it.owner in matched_char_names):
            matched_items.append(it)

    matched_factions = [f for f in db.factions if f.name and f.name in query_text]
    matched_locations = [loc for loc in db.locations if loc.name and loc.name in query_text]

    lines = ["## 按需召回上下文（仅注入本章涉及词条 + 滑动窗口摘要）", ""]

    if volume_summary.strip():
        lines.extend(["### 本卷核心进度摘要", volume_summary.strip(), ""])

    if ledger.chapters:
        lines.append(f"### 最近 {recent_chapters} 章滑动窗口详细摘要")
        for rec in ledger.chapters[-recent_chapters:]:
            lines.append(f"- **第{rec.chapter_num}章《{rec.title}》**（{rec.timeline_marker}）：{rec.summary}")
        lines.append("")

    if matched_chars:
        lines.append("### 命中角色卡（严格遵守当前境界、伤势、立场与口头禅）")
        for c in matched_chars:
            inj = f"伤势：{'、'.join(c.injuries)}" if c.injuries else "无伤势"
            alias = f"/别名:{','.join(c.aliases)}" if c.aliases else ""
            lines.append(
                f"- **{c.name}{alias}** [{c.life_status} | {c.power_tier or '常规'} | {inj} | 位置:{c.current_location or '未知'}]："
                f"动机={c.core_desire}；立场={c.current_stance}；腔调={c.speech_style}；口头禅={'/'.join(c.catchphrases) or '无'}；"
                f"与主角关系={c.relation_to_protagonist}；认知盲区={'；'.join(c.blindspots) or '无'}"
            )
        lines.append("")

    if matched_items:
        lines.append("### 命中道具/装备状态（严禁误用已消耗物品）")
        for it in matched_items:
            lines.append(
                f"- **{it.name}**（归属:{it.owner} | 数量:{it.quantity} | 状态:{it.durability_status}）：{it.effect}（代价:{it.cost}）"
            )
        lines.append("")

    if matched_factions:
        lines.append("### 命中势力关系")
        for fa in matched_factions:
            rels = "；".join(f"{k}:{v}" for k, v in fa.relations.items())
            lines.append(f"- **{fa.name}**（{fa.alignment}，首领:{fa.leader}）：{rels}")
        lines.append("")

    if matched_locations:
        lines.append("### 命中地理与移动耗时约束（严禁地理闪现）")
        for loc in matched_locations:
            travels = "、".join(f"到{k}需{v:g}小时" for k, v in loc.travel_times_hours.items())
            lines.append(f"- **{loc.name}**（{loc.region}）：{loc.description}（{travels or '无耗时记录'}）")
        lines.append("")

    return {
        "matched_characters": [c.name for c in matched_chars],
        "matched_items": [i.name for i in matched_items],
        "matched_factions": [f.name for f in matched_factions],
        "matched_locations": [loc.name for loc in matched_locations],
        "context_markdown": "\n".join(lines).strip(),
    }
