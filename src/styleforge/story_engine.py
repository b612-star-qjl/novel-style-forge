"""Long-form story serialization engine supporting both Zero-API Web Relay and optional Gemini API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from styleforge.composer import compose_writing_prompt
from styleforge.importer import extract_json_objects, load_asset_pack
from styleforge.models import SCENE_TYPES, StyleAssetPack
from styleforge.story_models import (
    CanonFact,
    CanonLedger,
    ChapterBranchSet,
    ChapterSummaryRecord,
    CharacterProfile,
    EditorAuditReport,
    EditorIssue,
    ForeshadowHook,
    PlotBranch,
    StoryProjectConfig,
)
from styleforge.story_prompts import (
    build_branch_options_prompt,
    build_canon_update_prompt,
    build_characters_prompt,
    build_continuity_fix_prompt,
    build_editor_audit_prompt,
    build_session_handoff_prompt,
    build_worldbuild_prompt,
    format_canon_summary_block,
    format_character_stance_matrix,
)


def _story_dir(workspace: Path) -> Path:
    return workspace / "story"


def _try_load_pack(workspace: Path) -> StyleAssetPack | None:
    try:
        return load_asset_pack(workspace)
    except FileNotFoundError:
        return None


def load_story_config(workspace: Path) -> StoryProjectConfig:
    path = _story_dir(workspace) / "project.json"
    if not path.exists():
        raise FileNotFoundError(
            f"未初始化新故事项目：{path}。请先运行 `styleforge story init \"{workspace}\" --title \"书名\" --premise \"创意\"`。"
        )
    return StoryProjectConfig.from_dict(json.loads(path.read_text(encoding="utf-8")))


def load_characters(workspace: Path) -> list[CharacterProfile]:
    path = _story_dir(workspace) / "characters.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("characters", raw) if isinstance(raw, dict) else raw
    return [CharacterProfile.from_dict(x) for x in items]


def save_characters(workspace: Path, characters: list[CharacterProfile]) -> Path:
    sdir = _story_dir(workspace)
    sdir.mkdir(parents=True, exist_ok=True)
    json_path = sdir / "characters.json"
    json_path.write_text(
        json.dumps({"characters": [c.to_dict() for c in characters]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_lines = ["# 核心人物小传与立场矩阵", ""]
    for c in characters:
        md_lines.extend(
            [
                f"## {c.name}（{c.role} · {c.faction}）",
                f"- **人物小传**：{c.bio_summary}",
                f"- **核心执念**：{c.core_desire}",
                f"- **当前立场**：{c.current_stance}（底线：{c.bottom_line}）",
                f"- **说话腔调**：{c.speech_style}",
                f"- **当前状态**：{c.current_status}",
                f"- **已知秘密**：{'；'.join(c.secrets_known) or '无'}",
                f"- **认知盲区**：{'；'.join(c.blindspots) or '无'}",
                "",
            ]
        )
    (sdir / "characters.md").write_text("\n".join(md_lines).strip() + "\n", encoding="utf-8")
    return json_path


def load_canon_ledger(workspace: Path) -> CanonLedger:
    path = _story_dir(workspace) / "canon_ledger.json"
    if not path.exists():
        return CanonLedger()
    return CanonLedger.from_dict(json.loads(path.read_text(encoding="utf-8")))


def save_canon_ledger(workspace: Path, ledger: CanonLedger) -> Path:
    sdir = _story_dir(workspace)
    sdir.mkdir(parents=True, exist_ok=True)
    json_path = sdir / "canon_ledger.json"
    json_path.write_text(
        json.dumps(ledger.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (sdir / "canon_ledger.md").write_text(
        format_canon_summary_block(ledger, recent_chapters=100) + "\n",
        encoding="utf-8",
    )
    return json_path


def init_story_project(
    workspace: Path,
    title: str,
    premise: str,
    genre: str = "权谋/悬疑/群像",
    target_chapters: int = 40,
    rotate_every: int = 4,
    audit_every: int = 4,
) -> StoryProjectConfig:
    """Initialize a long-form story workspace inside a StyleForge workspace."""
    sdir = _story_dir(workspace)
    for sub in ("prompts", "chapters", "branches", "sessions", "audits"):
        (sdir / sub).mkdir(parents=True, exist_ok=True)

    cfg = StoryProjectConfig(
        title=title,
        genre=genre,
        premise=premise,
        target_chapters=target_chapters,
        rotate_every=max(1, rotate_every),
        audit_every=max(1, audit_every),
    )
    (sdir / "project.json").write_text(
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not (sdir / "canon_ledger.json").exists():
        save_canon_ledger(workspace, CanonLedger())
    return cfg


def prepare_worldbuild(workspace: Path) -> Path:
    """Write the World Bible + Main Outline generation prompt for Gemini Web / AI Studio."""
    cfg = load_story_config(workspace)
    pack = _try_load_pack(workspace)
    prompt = build_worldbuild_prompt(cfg, pack=pack)
    out = _story_dir(workspace) / "prompts" / "01_worldbuild_prompt.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    return out


def import_worldbuild(workspace: Path, reply_text: str) -> tuple[Path, Path]:
    """Split and save Gemini's World Bible + Main Story Outline reply."""
    sdir = _story_dir(workspace)
    sdir.mkdir(parents=True, exist_ok=True)

    # Split cleanly at `# 长篇故事主线大纲` or `# 故事大纲` / `## 长篇故事主线大纲`
    split_match = re.search(
        r"(?m)^#{1,2}\s*(?:第二部分[：:]\s*)?`?#?\s*(?:长篇故事主线大纲|故事主线大纲|主线大纲|故事大纲)",
        reply_text,
    )
    if split_match:
        world_part = reply_text[: split_match.start()].strip()
        outline_part = reply_text[split_match.start() :].strip()
    else:
        world_part = reply_text.strip()
        outline_part = reply_text.strip()

    world_path = sdir / "world_bible.md"
    outline_path = sdir / "main_outline.md"
    world_path.write_text(world_part + "\n", encoding="utf-8")
    outline_path.write_text(outline_part + "\n", encoding="utf-8")
    return world_path, outline_path


def _read_world_and_outline(workspace: Path) -> tuple[str, str]:
    sdir = _story_dir(workspace)
    wb = (sdir / "world_bible.md").read_text(encoding="utf-8") if (sdir / "world_bible.md").exists() else ""
    mo = (sdir / "main_outline.md").read_text(encoding="utf-8") if (sdir / "main_outline.md").exists() else ""
    return wb, mo


def prepare_characters(workspace: Path, character_count: int = 6) -> Path:
    """Write the Character Biography & Stance Matrix generation prompt."""
    cfg = load_story_config(workspace)
    pack = _try_load_pack(workspace)
    wb, mo = _read_world_and_outline(workspace)
    prompt = build_characters_prompt(
        config=cfg,
        world_bible=wb,
        main_outline=mo,
        character_count=character_count,
        pack=pack,
    )
    out = _story_dir(workspace) / "prompts" / "02_characters_prompt.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    return out


def import_characters(workspace: Path, reply_text: str) -> list[CharacterProfile]:
    """Parse Gemini's JSON character profiles and save both JSON and readable Markdown."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError("未能从人物小传回复中解析出合法 JSON 代码块。")

    profiles: list[CharacterProfile] = []
    seen: set[str] = set()
    for obj in objs:
        raw_list = obj.get("characters", [])
        if not isinstance(raw_list, list):
            continue
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            prof = CharacterProfile.from_dict(item)
            if prof.name and prof.name not in seen:
                seen.add(prof.name)
                profiles.append(prof)

    if not profiles:
        raise ValueError("JSON 中未包含有效的人物对象（需包含 `characters` 数组与 `name` 字段）。")

    save_characters(workspace, profiles)
    return profiles


def prepare_branches(
    workspace: Path,
    chapter_num: int,
    user_focus: str = "",
) -> Path:
    """Write the pre-chapter 3-Branch Plot Fork prompt for Gemini Web / AI Studio."""
    cfg = load_story_config(workspace)
    wb, mo = _read_world_and_outline(workspace)
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    prompt = build_branch_options_prompt(
        config=cfg,
        chapter_num=chapter_num,
        world_bible=wb,
        main_outline=mo,
        characters=chars,
        ledger=ledger,
        user_focus=user_focus,
    )
    out = _story_dir(workspace) / "branches" / f"ch_{chapter_num:03d}_branch_prompt.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    return out


def import_branches(
    workspace: Path,
    chapter_num: int,
    reply_text: str,
) -> ChapterBranchSet:
    """Parse Gemini's 3-branch JSON output and render a readable decision sheet for the user."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError(f"无法从第 {chapter_num} 章分支回复中解析出合法 JSON。")

    branches: list[PlotBranch] = []
    for obj in objs:
        for item in obj.get("branches", []):
            if isinstance(item, dict):
                b = PlotBranch.from_dict(item)
                if b.title:
                    branches.append(b)
    if not branches:
        raise ValueError("分支 JSON 中未找到有效的 `branches` 选项。")

    bset = ChapterBranchSet(chapter_num=chapter_num, branches=branches)
    _save_branch_set(workspace, bset)
    return bset


def _save_branch_set(workspace: Path, bset: ChapterBranchSet) -> tuple[Path, Path]:
    bdir = _story_dir(workspace) / "branches"
    bdir.mkdir(parents=True, exist_ok=True)
    jpath = bdir / f"ch_{bset.chapter_num:03d}_branches.json"
    jpath.write_text(json.dumps(bset.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 第 {bset.chapter_num} 章写前走向分支挑选单",
        "",
        f"- **当前状态**：{'已锁定分支 ' + bset.selected_option if bset.selected_option else '⏳ 待作者拍板挑选（请运行 styleforge story pick-branch）'}",
        "",
    ]
    for b in bset.branches:
        beats = "\n".join(f"  {i}. {bt}" for i, bt in enumerate(b.chapter_beats, start=1))
        cast = "、".join(b.active_characters) or "待定"
        lines.extend(
            [
                f"## 分支 {b.option_id}：{b.title}",
                f"- **核心冲突**：{b.core_conflict}",
                f"- **人物立场交锋**：{b.stance_collision}",
                f"- **出场人物**：{cast} | **推荐场景**：`{b.recommended_scene}`",
                f"- **分场节拍**：\n{beats}",
                f"- **短期代价**：{b.short_term_cost}",
                f"- **长线影响**：{b.long_term_ripple}",
                "",
                "---",
                "",
            ]
        )
    mpath = bdir / f"ch_{bset.chapter_num:03d}_branches.md"
    mpath.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return jpath, mpath


def load_branch_set(workspace: Path, chapter_num: int) -> ChapterBranchSet:
    jpath = _story_dir(workspace) / "branches" / f"ch_{chapter_num:03d}_branches.json"
    if not jpath.exists():
        raise FileNotFoundError(
            f"未找到第 {chapter_num} 章的候选分支文件：{jpath}。请先运行 `styleforge story branch` 生成并导入分支。"
        )
    return ChapterBranchSet.from_dict(json.loads(jpath.read_text(encoding="utf-8")))


def pick_branch(
    workspace: Path,
    chapter_num: int,
    choice: str,
    custom_adjustment: str = "",
) -> ChapterBranchSet:
    """Lock the user's selected plot branch (A/B/C or CUSTOM) into the chapter's writing outline."""
    bset = load_branch_set(workspace, chapter_num)
    norm = choice.strip().upper()

    chosen: PlotBranch | None = None
    if norm != "CUSTOM":
        for b in bset.branches:
            if b.option_id.upper() == norm:
                chosen = b
                break
        if chosen is None:
            avail = ", ".join(b.option_id for b in bset.branches)
            raise ValueError(f"无效分支选项 `{choice}`，可选：{avail} 或 CUSTOM。")
    elif not custom_adjustment.strip():
        raise ValueError("选择 CUSTOM 分支时必须通过 --custom 提供你的自定义走向细纲。")

    if chosen is not None:
        beats_md = "\n".join(f"{i}. {bt}" for i, bt in enumerate(chosen.chapter_beats, start=1))
        adj_block = (
            f"\n### 作者拍板微调要求（最高优先级）\n{custom_adjustment.strip()}\n"
            if custom_adjustment.strip()
            else ""
        )
        locked_outline = (
            f"## 第 {chapter_num} 章定稿细纲（已选定分支 {chosen.option_id}：{chosen.title}）\n"
            f"- **核心冲突**：{chosen.core_conflict}\n"
            f"- **人物立场交锋**：{chosen.stance_collision}\n"
            f"- **推荐主场景**：`{chosen.recommended_scene}`\n\n"
            f"### 章节推进节拍\n{beats_md}\n"
            f"{adj_block}"
        ).strip()
        locked_cast = list(chosen.active_characters)
    else:
        locked_outline = f"## 第 {chapter_num} 章定稿细纲（作者自定义走向）\n{custom_adjustment.strip()}"
        locked_cast = []

    bset.selected_option = norm
    bset.custom_adjustment = custom_adjustment.strip()
    bset.locked_outline = locked_outline
    bset.locked_cast = locked_cast
    _save_branch_set(workspace, bset)

    outline_path = _story_dir(workspace) / "chapters" / f"ch_{chapter_num:03d}_outline.md"
    outline_path.parent.mkdir(parents=True, exist_ok=True)
    outline_path.write_text(locked_outline + "\n", encoding="utf-8")
    return bset


def compose_story_chapter(
    workspace: Path,
    chapter_num: int,
    mode: str = "two-pass",
    stage: str = "auto",
    draft: str = "",
    outline_override: str = "",
    cast_names: list[str] | None = None,
    scene_type: str | None = None,
    target_words: int = 2200,
    top_k: int = 3,
    query_embedding: list[float] | None = None,
) -> dict[str, Any]:
    """Compose a chapter writing prompt combining StyleAssetPack + chosen branch + Character Stances + Canon Ledger."""
    cfg = load_story_config(workspace)
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    wb, _ = _read_world_and_outline(workspace)

    # Load locked branch outline if not explicitly overridden
    locked_outline = outline_override.strip()
    inferred_cast: list[str] = list(cast_names or [])
    inferred_scene = scene_type

    bpath = _story_dir(workspace) / "branches" / f"ch_{chapter_num:03d}_branches.json"
    if not locked_outline and bpath.exists():
        bset = ChapterBranchSet.from_dict(json.loads(bpath.read_text(encoding="utf-8")))
        if not bset.selected_option or not bset.locked_outline:
            raise RuntimeError(
                f"第 {chapter_num} 章分支尚未由你拍板挑选！请先查看 `{bpath.with_suffix('.md')}` "
                f"并运行 `styleforge story pick-branch \"{workspace}\" --chapter {chapter_num} --choice A|B|C`。"
            )
        locked_outline = bset.locked_outline
        if not inferred_cast:
            inferred_cast = list(bset.locked_cast)
        if not inferred_scene:
            for b in bset.branches:
                if b.option_id.upper() == bset.selected_option.upper() and b.recommended_scene in SCENE_TYPES:
                    inferred_scene = b.recommended_scene
                    break

    if not locked_outline and not draft.strip():
        raise ValueError(
            f"第 {chapter_num} 章既没有锁定的分支细纲，也没有传入 --outline 或 --draft。"
        )

    # Auto-detect mentioned characters from outline/draft if cast wasn't explicitly specified
    if not inferred_cast and chars:
        probe = locked_outline + "\n" + draft
        matched = [c.name for c in chars if c.name in probe]
        inferred_cast = matched if matched else [c.name for c in chars]

    stance_block = format_character_stance_matrix(chars, active_names=inferred_cast)
    canon_block = format_canon_summary_block(ledger, recent_chapters=4)
    world_rules = wb[:1200].strip()

    story_context_parts = [
        f"### 新书：《{cfg.title}》第 {chapter_num} 章（严禁吃书、严禁人物 OOC）",
    ]
    if stance_block:
        story_context_parts.append(stance_block)
    if canon_block:
        story_context_parts.append(canon_block)
    if world_rules:
        story_context_parts.append(f"### 世界观硬规则速查\n{world_rules}")

    composed = compose_writing_prompt(
        workspace=workspace,
        mode=mode,
        outline=locked_outline,
        draft=draft,
        scene_type=inferred_scene,
        target_words=target_words,
        top_k=top_k,
        story_context="\n\n".join(story_context_parts),
        stage=stage,
        query_embedding=query_embedding,
    )

    # Check whether rotation or 4-chapter audit is overdue before writing
    alerts = get_serialization_alerts(workspace, upcoming_chapter=chapter_num)
    composed["chapter_num"] = chapter_num
    composed["active_cast"] = inferred_cast
    composed["alerts"] = alerts
    return composed


def get_serialization_alerts(workspace: Path, upcoming_chapter: int | None = None) -> list[str]:
    """Check whether a 4-chapter Senior Editor Audit or Fresh-Chat Rotation is due."""
    cfg = load_story_config(workspace)
    ledger = load_canon_ledger(workspace)
    committed = max((c.chapter_num for c in ledger.chapters), default=0)
    alerts: list[str] = []

    if committed > 0 and (committed - ledger.last_audited_chapter) >= cfg.audit_every:
        start = ledger.last_audited_chapter + 1
        alerts.append(
            f"🔍 已累计完成第 {start}~{committed} 章（满 {cfg.audit_every} 章），请执行资深编辑审校防止吃书："
            f"`styleforge story audit \"{workspace}\" --start {start} --end {committed}`"
        )

    if committed > 0 and (committed - ledger.last_rotated_after_chapter) >= cfg.rotate_every:
        next_ch = upcoming_chapter or (committed + 1)
        alerts.append(
            f"🔄 当前对话已连续推进 {committed - ledger.last_rotated_after_chapter} 章（阈值 {cfg.rotate_every} 章），"
            f"建议立即换新对话防上下文过长吃书：`styleforge story handoff \"{workspace}\" --from-chapter {next_ch}`"
        )
    return alerts


def commit_chapter(
    workspace: Path,
    chapter_num: int,
    chapter_text: str,
    title: str = "",
) -> dict[str, Any]:
    """Save a finished chapter file and prepare the Canon Ledger extraction prompt."""
    ch_title = title.strip() or f"第{chapter_num}章"
    ch_dir = _story_dir(workspace) / "chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    ch_path = ch_dir / f"ch_{chapter_num:03d}.md"
    ch_path.write_text(chapter_text.strip() + "\n", encoding="utf-8")

    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    prompt = build_canon_update_prompt(
        chapter_num=chapter_num,
        chapter_title=ch_title,
        chapter_text=chapter_text,
        characters=chars,
        ledger=ledger,
    )
    prompt_path = ch_dir / f"ch_{chapter_num:03d}_canon_prompt.md"
    prompt_path.write_text(prompt, encoding="utf-8")

    return {
        "chapter_path": ch_path,
        "canon_prompt_path": prompt_path,
        "title": ch_title,
    }


def import_canon_update(
    workspace: Path,
    chapter_num: int,
    reply_text: str,
    chapter_file: Path | None = None,
) -> dict[str, Any]:
    """Merge Gemini's chapter canon extraction JSON into CanonLedger and CharacterProfiles."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError(f"无法从第 {chapter_num} 章入库回复中解析出合法 JSON。")

    data = objs[0]
    ledger = load_canon_ledger(workspace)
    chars = load_characters(workspace)

    rec = ChapterSummaryRecord(
        chapter_num=chapter_num,
        title=str(data.get("title", f"第{chapter_num}章")),
        summary=str(data.get("summary", "")).strip(),
        timeline_marker=str(data.get("timeline_marker", "")).strip() or ledger.current_timeline,
        ending_hook=str(data.get("ending_hook", "")).strip(),
        active_characters=[str(x) for x in data.get("active_characters", [])],
        file_path=str(chapter_file or (_story_dir(workspace) / "chapters" / f"ch_{chapter_num:03d}.md")),
    )
    # Replace existing record for same chapter if re-committing after audit fix
    ledger.chapters = [c for c in ledger.chapters if c.chapter_num != chapter_num]
    ledger.chapters.append(rec)
    ledger.chapters.sort(key=lambda c: c.chapter_num)
    if rec.timeline_marker:
        ledger.current_timeline = rec.timeline_marker

    # Replace facts for this chapter cleanly
    ledger.facts = [f for f in ledger.facts if f.chapter_num != chapter_num]
    for raw_f in data.get("new_facts", []):
        if isinstance(raw_f, dict) and str(raw_f.get("fact", "")).strip():
            ledger.facts.append(
                CanonFact(
                    chapter_num=chapter_num,
                    category=str(raw_f.get("category", "rule")),
                    fact=str(raw_f["fact"]).strip(),
                    status="active",
                )
            )

    # New hooks & paid-off hooks
    existing_hook_ids = {h.hook_id for h in ledger.hooks}
    for idx, raw_h in enumerate(data.get("new_hooks", []), start=1):
        if isinstance(raw_h, dict) and str(raw_h.get("description", "")).strip():
            hid = str(raw_h.get("hook_id", f"H{chapter_num:02d}-{idx}")).strip()
            if hid not in existing_hook_ids:
                ledger.hooks.append(
                    ForeshadowHook(
                        hook_id=hid,
                        planted_chapter=chapter_num,
                        description=str(raw_h["description"]).strip(),
                        status="open",
                    )
                )
                existing_hook_ids.add(hid)

    paid_ids = {str(x).strip() for x in data.get("paid_off_hook_ids", [])}
    for h in ledger.hooks:
        if h.hook_id in paid_ids and h.status == "open":
            h.status = "paid_off"
            h.paid_off_chapter = chapter_num

    # Update CharacterProfiles (status, stance, newly learned secrets removed from blindspots)
    char_map = {c.name: c for c in chars}
    updated_chars: list[str] = []
    for upd in data.get("character_updates", []):
        if not isinstance(upd, dict):
            continue
        name = str(upd.get("name", "")).strip()
        if name not in char_map:
            continue
        prof = char_map[name]
        if str(upd.get("current_status", "")).strip():
            prof.current_status = str(upd["current_status"]).strip()
        if str(upd.get("current_stance", "")).strip():
            prof.current_stance = str(upd["current_stance"]).strip()
        for sec in upd.get("newly_learned_secrets", []):
            s = str(sec).strip()
            if s and s not in prof.secrets_known:
                prof.secrets_known.append(s)
            # Remove matching blindspot entries
            prof.blindspots = [b for b in prof.blindspots if s not in b and b not in s]
        updated_chars.append(name)

    save_canon_ledger(workspace, ledger)
    if updated_chars:
        save_characters(workspace, chars)

    alerts = get_serialization_alerts(workspace, upcoming_chapter=chapter_num + 1)
    return {
        "record": rec,
        "updated_characters": updated_chars,
        "alerts": alerts,
    }


def build_session_handoff(
    workspace: Path,
    from_chapter: int | None = None,
) -> Path:
    """Create a fresh-chat handoff bundle to rotate Gemini conversations and prevent context retcons."""
    cfg = load_story_config(workspace)
    wb, mo = _read_world_and_outline(workspace)
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    pack = _try_load_pack(workspace)

    committed = max((c.chapter_num for c in ledger.chapters), default=0)
    next_ch = from_chapter or (committed + 1)

    # Pull tail (~600 chars) of previous chapter for seamless scene continuation
    last_excerpt = ""
    prev_path = _story_dir(workspace) / "chapters" / f"ch_{next_ch - 1:03d}.md"
    if next_ch > 1 and prev_path.exists():
        raw_prev = prev_path.read_text(encoding="utf-8").strip()
        last_excerpt = raw_prev[-600:] if len(raw_prev) > 600 else raw_prev

    handoff_md = build_session_handoff_prompt(
        config=cfg,
        next_chapter_num=next_ch,
        world_bible=wb,
        main_outline=mo,
        characters=chars,
        ledger=ledger,
        last_chapter_excerpt=last_excerpt,
        pack=pack,
    )

    end_ch = next_ch + cfg.rotate_every - 1
    out_path = (
        _story_dir(workspace)
        / "sessions"
        / f"session_ch{next_ch:03d}_to_ch{end_ch:03d}_handoff.md"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(handoff_md, encoding="utf-8")

    # Record rotation checkpoint
    ledger.last_rotated_after_chapter = max(ledger.last_rotated_after_chapter, next_ch - 1)
    save_canon_ledger(workspace, ledger)
    return out_path


def prepare_editor_audit(
    workspace: Path,
    chapter_start: int | None = None,
    chapter_end: int | None = None,
) -> tuple[Path, int, int]:
    """Prepare the 4-chapter Senior Editor Continuity & Anti-Retcon Audit prompt."""
    cfg = load_story_config(workspace)
    wb, _ = _read_world_and_outline(workspace)
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    pack = _try_load_pack(workspace)

    committed = max((c.chapter_num for c in ledger.chapters), default=0)
    start = chapter_start or (ledger.last_audited_chapter + 1)
    end = chapter_end or min(committed, start + cfg.audit_every - 1)
    if end < start:
        raise ValueError(f"没有可审校的新章节（当前已入库至第 {committed} 章，上次审校至第 {ledger.last_audited_chapter} 章）。")

    rec_map = {c.chapter_num: c for c in ledger.chapters}
    chapters_text: list[tuple[int, str, str]] = []
    for num in range(start, end + 1):
        ch_path = _story_dir(workspace) / "chapters" / f"ch_{num:03d}.md"
        if not ch_path.exists():
            raise FileNotFoundError(f"缺少第 {num} 章正文文件：{ch_path}")
        title = rec_map[num].title if num in rec_map else f"第{num}章"
        chapters_text.append((num, title, ch_path.read_text(encoding="utf-8")))

    prompt = build_editor_audit_prompt(
        config=cfg,
        chapter_start=start,
        chapter_end=end,
        chapters_text=chapters_text,
        world_bible=wb,
        characters=chars,
        ledger=ledger,
        pack=pack,
    )

    out_path = _story_dir(workspace) / "audits" / f"audit_ch{start:03d}_ch{end:03d}_prompt.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(prompt, encoding="utf-8")
    return out_path, start, end


def import_editor_audit(
    workspace: Path,
    reply_text: str,
) -> dict[str, Any]:
    """Import Senior Editor Audit JSON, save readable report, and generate per-chapter fix prompts."""
    objs = extract_json_objects(reply_text)
    if not objs:
        raise ValueError("无法从资深编辑审校回复中解析出合法 JSON 代码块。")

    report = EditorAuditReport.from_dict(objs[0])
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    pack = _try_load_pack(workspace)

    audit_dir = _story_dir(workspace) / "audits"
    audit_dir.mkdir(parents=True, exist_ok=True)
    stem = f"audit_ch{report.chapter_start:03d}_ch{report.chapter_end:03d}"

    (audit_dir / f"{stem}_report.json").write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Render readable Markdown audit report
    sev_icon = {"critical": "🔴 严重", "major": "🟡 较重", "minor": "🟢 轻微"}
    md_lines = [
        f"# 资深主编审校报告（第 {report.chapter_start} ~ {report.chapter_end} 章）",
        "",
        f"## 主编总评\n{report.overall_assessment}",
        "",
        f"## 发现问题清单（共 {len(report.issues)} 项）",
        "",
    ]
    if not report.issues:
        md_lines.append("✅ 本轮 4 章连贯性、人物立场与信息差完全过关，未发现明显吃书矛盾！")
    else:
        for iss in report.issues:
            md_lines.extend(
                [
                    f"### [{iss.issue_id}] 第 {iss.chapter_num} 章 · {sev_icon.get(iss.severity, iss.severity)} · `{iss.category}`",
                    f"- **问题原句**：`{iss.quote}`",
                    f"- **矛盾剖析**：{iss.conflict_explanation}",
                    f"- **修改方案**：{iss.fix_plan}",
                    "",
                ]
            )
    if report.canon_corrections:
        md_lines.extend(["## 事实账本补充建议", ""])
        for corr in report.canon_corrections:
            md_lines.append(f"- {corr}")

    report_md_path = audit_dir / f"{stem}_report.md"
    report_md_path.write_text("\n".join(md_lines).strip() + "\n", encoding="utf-8")

    # Generate surgical fix prompts grouped by affected chapter
    by_chapter: dict[int, list[EditorIssue]] = {}
    for iss in report.issues:
        by_chapter.setdefault(iss.chapter_num, []).append(iss)

    rec_map = {c.chapter_num: c for c in ledger.chapters}
    fix_prompts: dict[int, Path] = {}
    for ch_num, ch_issues in sorted(by_chapter.items()):
        ch_path = _story_dir(workspace) / "chapters" / f"ch_{ch_num:03d}.md"
        if not ch_path.exists():
            continue
        title = rec_map[ch_num].title if ch_num in rec_map else f"第{ch_num}章"
        fix_md = build_continuity_fix_prompt(
            chapter_num=ch_num,
            chapter_title=title,
            chapter_text=ch_path.read_text(encoding="utf-8"),
            issues=ch_issues,
            characters=chars,
            pack=pack,
        )
        fpath = audit_dir / f"fix_ch{ch_num:03d}_prompt.md"
        fpath.write_text(fix_md, encoding="utf-8")
        fix_prompts[ch_num] = fpath

    # Advance last_audited_chapter checkpoint
    ledger.last_audited_chapter = max(ledger.last_audited_chapter, report.chapter_end)
    save_canon_ledger(workspace, ledger)

    return {
        "report": report,
        "report_md_path": report_md_path,
        "fix_prompts": fix_prompts,
    }


def get_story_status(workspace: Path) -> dict[str, Any]:
    """Summarize story progress, character count, canon ledger, and pending rotation/audit alerts."""
    cfg = load_story_config(workspace)
    wb, mo = _read_world_and_outline(workspace)
    chars = load_characters(workspace)
    ledger = load_canon_ledger(workspace)
    committed = max((c.chapter_num for c in ledger.chapters), default=0)

    return {
        "title": cfg.title,
        "genre": cfg.genre,
        "has_world_bible": bool(wb.strip()),
        "has_main_outline": bool(mo.strip()),
        "character_count": len(chars),
        "committed_chapters": committed,
        "target_chapters": cfg.target_chapters,
        "active_facts": sum(1 for f in ledger.facts if f.status == "active"),
        "open_hooks": sum(1 for h in ledger.hooks if h.status == "open"),
        "last_audited_chapter": ledger.last_audited_chapter,
        "last_rotated_after_chapter": ledger.last_rotated_after_chapter,
        "rotate_every": cfg.rotate_every,
        "audit_every": cfg.audit_every,
        "alerts": get_serialization_alerts(workspace),
    }
