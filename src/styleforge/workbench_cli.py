"""CLI command groups for the 6 Web-Novel Workbench modules: wiki, outline, edit, check, toolbox."""

from __future__ import annotations

import argparse
from pathlib import Path

from styleforge.editor_tools import (
    EMOTION_AMPLIFY_GUIDES,
    GENRE_PRESETS,
    build_cliffhanger_hooks_prompt,
    build_golden_three_prompt,
    build_scene_expand_prompt,
    build_selection_tool_prompt,
    clone_author_style,
    list_genre_presets,
)
from styleforge.outline import (
    VolumePlan,
    add_timeline_entry,
    add_tracked_hook,
    build_chapter_scene_plan_prompt,
    get_overdue_hooks,
    import_chapter_scene_plan,
    load_outline_tree,
    resolve_tracked_hook,
    save_outline_tree,
)
from styleforge.quality_gate import (
    check_chapter_consistency,
    check_pacing_and_mobile_readability,
    check_platform_compliance,
    format_full_check_markdown,
)
from styleforge.story_engine import load_story_config
from styleforge.wiki import (
    FactionCard,
    ItemCard,
    LocationCard,
    WikiCharacterCard,
    build_state_diff_extraction_prompt,
    confirm_pending_updates,
    load_pending_updates,
    load_wiki_db,
    recall_relevant_wiki,
    stage_pending_updates_from_reply,
    upsert_character_card,
    upsert_faction_card,
    upsert_item_card,
    upsert_location_card,
)
from styleforge.workbench_utils import (
    export_publish_ready,
    generate_catchy_titles,
    generate_names,
    list_snapshots,
    rollback_snapshot,
    save_snapshot,
)


def _cmd_wiki_add_char(args: argparse.Namespace) -> int:
    card = WikiCharacterCard(
        name=args.name,
        aliases=[x.strip() for x in args.aliases.split(",") if x.strip()],
        appearance_tags=[x.strip() for x in args.appearance.split(",") if x.strip()],
        personality=args.personality,
        catchphrases=[x.strip() for x in args.catchphrases.split(",") if x.strip()],
        power_tier=args.tier,
        core_desire=args.desire,
        current_stance=args.stance,
        speech_style=args.speech,
        relation_to_protagonist=args.relation,
        life_status=args.status,
        injuries=[x.strip() for x in args.injuries.split(",") if x.strip()],
        current_location=args.location,
    )
    upsert_character_card(Path(args.workspace), card)
    print(f"✅ 已保存角色 Wiki 卡：「{card.name}」（境界:{card.power_tier or '常规'} | 状态:{card.life_status}）")
    return 0


def _cmd_wiki_add_item(args: argparse.Namespace) -> int:
    card = ItemCard(
        name=args.name,
        category=args.category,
        effect=args.effect,
        cost=args.cost,
        owner=args.owner,
        quantity=args.quantity,
        durability_status=args.status,
    )
    upsert_item_card(Path(args.workspace), card)
    print(f"✅ 已保存道具/法宝卡：「{card.name}」（归属:{card.owner or '无主'} | 数量:{card.quantity}）")
    return 0


def _cmd_wiki_add_location(args: argparse.Namespace) -> int:
    travels: dict[str, float] = {}
    for pair in (args.travel or "").split(","):
        if ":" in pair:
            k, v = pair.split(":", 1)
            if k.strip():
                travels[k.strip()] = float(v.strip())
    card = LocationCard(
        name=args.name,
        region=args.region,
        description=args.desc,
        travel_times_hours=travels,
    )
    upsert_location_card(Path(args.workspace), card)
    print(f"✅ 已保存地理图谱卡：「{card.name}」（区域:{card.region} | 路程表:{travels}）")
    return 0


def _cmd_wiki_add_faction(args: argparse.Namespace) -> int:
    rels: dict[str, str] = {}
    for pair in (args.relations or "").split(","):
        if ":" in pair:
            k, v = pair.split(":", 1)
            if k.strip():
                rels[k.strip()] = v.strip()
    card = FactionCard(
        name=args.name,
        alignment=args.alignment,
        leader=args.leader,
        headquarters=args.hq,
        resources=args.resources,
        relations=rels,
    )
    upsert_faction_card(Path(args.workspace), card)
    print(f"✅ 已保存势力卡：「{card.name}」")
    return 0


def _cmd_wiki_diff(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.import_file:
        reply = Path(args.import_file).read_text(encoding="utf-8")
        staged = stage_pending_updates_from_reply(ws, args.chapter, reply)
        print(f"✅ 已暂存第 {args.chapter} 章的 {len(staged)} 条状态变更（等待作者一键确认）：")
        for c in staged:
            print(f"   - [{c.change_id}] ({c.change_type}) {c.target}: {c.summary}")
        print(f"\n👉 一键确认写入设定库：\n   styleforge wiki confirm \"{ws}\" --all")
        return 0

    text = Path(args.text).read_text(encoding="utf-8")
    prompt = build_state_diff_extraction_prompt(ws, args.chapter, text)
    out = ws / "story" / "prompts" / f"ch_{args.chapter:03d}_state_diff_prompt.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    print(f"✅ 已生成第 {args.chapter} 章动态状态变更提取 Prompt：\n   {out}")
    return 0


def _cmd_wiki_confirm(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.list_only:
        pending = [c for c in load_pending_updates(ws) if c.status == "pending"]
        print(f"待确认状态变更（共 {len(pending)} 条）：")
        for c in pending:
            print(f"   - [{c.change_id}] 第{c.chapter_num}章 {c.target}: {c.summary}")
        return 0

    accept = None if args.all else [x.strip() for x in (args.accept or "").split(",") if x.strip()]
    reject = [x.strip() for x in (args.reject or "").split(",") if x.strip()]
    res = confirm_pending_updates(ws, accept_ids=accept, reject_ids=reject)
    print(f"✅ 状态确认完成：已写入 {len(res['applied'])} 条，已拒绝 {len(res['rejected'])} 条。")
    return 0


def _cmd_wiki_recall(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    q = Path(args.query).read_text(encoding="utf-8") if Path(args.query).exists() else args.query
    res = recall_relevant_wiki(ws, query_text=q, recent_chapters=args.recent)
    print(
        f"✅ 按需召回完成：角色 {res['matched_characters']} | 道具 {res['matched_items']} | "
        f"势力 {res['matched_factions']} | 地点 {res['matched_locations']}"
    )
    if args.output:
        Path(args.output).write_text(res["context_markdown"], encoding="utf-8")
    else:
        print("\n" + res["context_markdown"])
    return 0


def _cmd_outline_scene_plan(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.import_file:
        plan = import_chapter_scene_plan(ws, args.chapter, Path(args.import_file).read_text(encoding="utf-8"))
        print(f"✅ 已导入第 {args.chapter} 章的 {len(plan.scenes)} 个细纲场景（Scene）：")
        for s in plan.scenes:
            print(f"   - [{s.scene_id}] {s.title}（{s.location} | {'、'.join(s.characters)} | ~{s.target_words}字）")
        return 0

    recalled = recall_relevant_wiki(ws, query_text=args.goal, recent_chapters=3)
    prompt = build_chapter_scene_plan_prompt(args.chapter, args.goal, wiki_context=recalled["context_markdown"], scene_count=args.scenes)
    out = ws / "story" / "prompts" / f"ch_{args.chapter:03d}_scenes_prompt.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    print(f"✅ 已生成第 {args.chapter} 章细纲拆解 Prompt：\n   {out}")
    return 0


def _cmd_outline_hook(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.resolve:
        ok = resolve_tracked_hook(ws, args.resolve, args.chapter)
        print(f"{'✅ 已标记伏笔回收' if ok else '⚠️ 未找到伏笔编号'}：{args.resolve}")
        return 0
    if args.check_overdue:
        overdue = get_overdue_hooks(ws, current_chapter=args.chapter)
        print(f"🔔 第 {args.chapter} 章伏笔板逾期提醒（共 {len(overdue)} 条）：")
        for h in overdue:
            print(f"   - [{h.hook_id}] 第{h.planted_chapter}章埋设（计划第{h.planned_payoff_chapter or '?'}章回收）：{h.summary}")
        return 0
    h = add_tracked_hook(ws, planted_chapter=args.chapter, summary=args.summary, planned_payoff_chapter=args.payoff)
    print(f"✅ 已录入伏笔 [{h.hook_id}]：{h.summary}")
    return 0


def _cmd_outline_timeline(args: argparse.Namespace) -> int:
    e = add_timeline_entry(Path(args.workspace), args.chapter, args.in_story_time, args.location, args.event)
    print(f"✅ 已登记双线时间轴：第{e.chapter_num}章 ↔ {e.in_story_time} @ {e.location}")
    return 0


def _cmd_edit_scene_expand(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    tree = load_outline_tree(ws)
    cp = next((c for c in tree.chapter_plans if c.chapter_num == args.chapter), None)
    if cp is None:
        raise FileNotFoundError(f"未找到第 {args.chapter} 章的场景细纲，请先运行 `styleforge outline scenes`。")
    scene = next((s for s in cp.scenes if s.scene_id.upper() == args.scene_id.upper()), None)
    if scene is None:
        raise ValueError(f"第 {args.chapter} 章中未找到场景 `{args.scene_id}`。")

    prev_tail = Path(args.prev_tail).read_text(encoding="utf-8") if args.prev_tail and Path(args.prev_tail).exists() else ""
    prompt = build_scene_expand_prompt(
        ws,
        chapter_num=args.chapter,
        scene=scene,
        visual_level=args.visual,
        dialogue_level=args.dialogue,
        action_level=args.action,
        genre_key=args.genre,
        previous_scene_tail=prev_tail,
    )
    out = Path(args.output) if args.output else (ws / "story" / "prompts" / f"ch_{args.chapter:03d}_{scene.scene_id}_expand.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    print(f"✅ 已生成分场景精控扩写 Prompt（画面:{args.visual}/5 对话:{args.dialogue}/5 动作:{args.action}/5）：\n   {out}")
    return 0


def _cmd_edit_shortcut(args: argparse.Namespace) -> int:
    text = Path(args.text).read_text(encoding="utf-8") if Path(args.text).exists() else args.text
    prompt = build_selection_tool_prompt(
        action=args.action,
        selected_text=text,
        target_words=args.words,
        emotion=args.emotion,
        style_hint=args.style_hint or "",
    )
    if args.output:
        Path(args.output).write_text(prompt, encoding="utf-8")
        print(f"✅ 已生成划词快捷指令 Prompt（{args.action}）：{args.output}")
    else:
        print(prompt)
    return 0


def _cmd_edit_golden_three(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    cfg = load_story_config(ws)
    tree = load_outline_tree(ws)
    prompt = build_golden_three_prompt(
        title=cfg.title,
        premise=cfg.premise,
        golden_finger=args.golden_finger or tree.golden_finger or "待补充金手指",
        genre_key=args.genre,
        chapter_num=args.chapter,
    )
    out = Path(args.output) if args.output else (ws / "story" / "prompts" / f"golden_ch_{args.chapter:02d}_prompt.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    print(f"✅ 已生成黄金三章引导 Prompt（第 {args.chapter} 章 · {args.genre}）：\n   {out}")
    return 0


def _cmd_edit_hooks(args: argparse.Namespace) -> int:
    text = Path(args.text).read_text(encoding="utf-8")
    prompt = build_cliffhanger_hooks_prompt(text, next_chapter_hint=args.next_hint or "")
    if args.output:
        Path(args.output).write_text(prompt, encoding="utf-8")
        print(f"✅ 已生成章末 3 版断章钩子 Prompt：{args.output}")
    else:
        print(prompt)
    return 0


def _cmd_edit_clone_author(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.samples]
    pack = clone_author_style(paths, Path(args.output), style_name=args.style_name, genre_key=args.genre)
    print(f"✅ 作者 1~3 章快速文风克隆完成：「{pack.style_name}」")
    print(f"   - 句均：{pack.target_metrics.avg_sentence_len}字 | 段均：{pack.target_metrics.avg_paragraph_len}字 | 对话占比：{pack.target_metrics.dialogue_ratio*100:.1f}%")
    print(f"   - 已同步导出 Gemini Gems 包：{Path(args.output) / 'gems_bundle'}")
    return 0


def _cmd_edit_genres(_args: argparse.Namespace) -> int:
    print("📚 内置 8 大网文流派节奏模板：")
    for gp in list_genre_presets():
        print(f"   - `{gp.key}` ({gp.name_zh}) | 推荐段长:{gp.recommended_para_chars[0]}~{gp.recommended_para_chars[1]}字 | 套路:{'、'.join(gp.trope_toolbox[:3])}")
    return 0


def _cmd_check_all(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    text_path = Path(args.text)
    text = text_path.read_text(encoding="utf-8")

    cons = check_chapter_consistency(ws, text)
    pacing = check_pacing_and_mobile_readability(text, max_mobile_para_chars=args.max_para, dry_window_chars=args.dry_window)
    custom_rules = ws / "story" / "custom_sensitive_words.json"
    comp = check_platform_compliance(text, platform=args.platform, custom_rules_path=custom_rules)

    md = format_full_check_markdown(cons, pacing, comp, platform=args.platform)
    out = Path(args.output) if args.output else (ws / "evaluations" / f"{text_path.stem}_preflight_check.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")

    print(f"✅ 交稿前综合体检完成（平台：{args.platform}）：")
    print(f"   - 一致性穿帮：{len(cons)} 处 | 手机超长段：{len(pacing.long_mobile_paragraphs)} 段 | 连续闷水段：{len(pacing.dry_stretches)} 处 | 合规预警：{len(comp)} 处")
    print(f"   - 完整报告：{out}")
    return 0


def _cmd_toolbox_names(args: argparse.Namespace) -> int:
    items = generate_names(category=args.category, style=args.style, count=args.count)
    print(f"✨ [{args.style} / {args.category}] 灵感生成结果：")
    print("   " + "、".join(items))
    return 0


def _cmd_toolbox_titles(args: argparse.Namespace) -> int:
    titles = generate_catchy_titles(args.chapter, args.keyword, args.conflict or "")
    print(f"🎯 第 {args.chapter} 章吸睛标题备选：")
    for t in titles:
        print(f"   - {t}")
    return 0


def _cmd_toolbox_snapshot(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.list_only:
        snaps = list_snapshots(ws, args.chapter)
        print(f"📸 第 {args.chapter} 章快照列表（共 {len(snaps)} 个）：")
        for s in snaps:
            print(f"   - {s['snap_id']} | {s['timestamp']} | {s['cjk_chars']}字 | {s['note']}")
        return 0
    if args.rollback:
        restored = rollback_snapshot(ws, args.chapter, args.rollback)
        print(f"✅ 已将第 {args.chapter} 章回滚至 {args.rollback}（原内容已自动备份）：{restored}")
        return 0
    src = Path(args.text) if args.text else (ws / "story" / "chapters" / f"ch_{args.chapter:03d}.md")
    meta = save_snapshot(ws, args.chapter, src.read_text(encoding="utf-8"), note=args.note or "手动快照")
    print(f"✅ 已保存快照 {meta['snap_id']}（{meta['cjk_chars']}字）")
    return 0


def _cmd_toolbox_publish(args: argparse.Namespace) -> int:
    res = export_publish_ready(
        source_path=Path(args.input),
        output_path=Path(args.output),
        indent=not args.no_indent,
        blank_line_between_paras=not args.no_blank_line,
    )
    print(f"✅ 已导出网文平台发布友好 TXT：{res['output_path']}")
    print(f"   - 段落数：{res['paragraph_count']} | 纯汉字：{res['cjk_chars']:,} 字 | 含标点非空字数：{res['non_whitespace_chars']:,} 字")
    return 0


def register_workbench_subcommands(parent_subparsers: argparse._SubParsersAction) -> None:
    """Attach `wiki`, `outline`, `edit`, `check`, and `toolbox` command groups to CLI."""
    # 1. wiki
    p_wiki = parent_subparsers.add_parser("wiki", help="结构化世界观设定库（角色/道具/势力/地理耗时、动态变更待确认、按需召回）")
    wsub = p_wiki.add_subparsers(dest="wiki_cmd", required=True)

    pwc = wsub.add_parser("add-char", help="新增或更新 Wiki 角色卡")
    pwc.add_argument("workspace")
    pwc.add_argument("--name", required=True)
    pwc.add_argument("--aliases", default="")
    pwc.add_argument("--appearance", default="")
    pwc.add_argument("--personality", default="")
    pwc.add_argument("--catchphrases", default="")
    pwc.add_argument("--tier", default="")
    pwc.add_argument("--desire", default="")
    pwc.add_argument("--stance", default="")
    pwc.add_argument("--speech", default="")
    pwc.add_argument("--relation", default="")
    pwc.add_argument("--status", default="存活")
    pwc.add_argument("--injuries", default="")
    pwc.add_argument("--location", default="")
    pwc.set_defaults(func=_cmd_wiki_add_char)

    pwi = wsub.add_parser("add-item", help="新增或更新道具/法宝/装备卡")
    pwi.add_argument("workspace")
    pwi.add_argument("--name", required=True)
    pwi.add_argument("--category", default="道具/法宝")
    pwi.add_argument("--effect", default="")
    pwi.add_argument("--cost", default="")
    pwi.add_argument("--owner", default="")
    pwi.add_argument("--quantity", type=int, default=1)
    pwi.add_argument("--status", default="完好")
    pwi.set_defaults(func=_cmd_wiki_add_item)

    pwl = wsub.add_parser("add-location", help="新增或更新地理与移动耗时卡（如 --travel 北境:72,京城:24）")
    pwl.add_argument("workspace")
    pwl.add_argument("--name", required=True)
    pwl.add_argument("--region", default="")
    pwl.add_argument("--desc", default="")
    pwl.add_argument("--travel", default="", help="到其他地点的耗时(小时)，格式 `地点A:24,地点B:72`")
    pwl.set_defaults(func=_cmd_wiki_add_location)

    pwf = wsub.add_parser("add-faction", help="新增或更新势力图谱卡")
    pwf.add_argument("workspace")
    pwf.add_argument("--name", required=True)
    pwf.add_argument("--alignment", default="中立")
    pwf.add_argument("--leader", default="")
    pwf.add_argument("--hq", default="")
    pwf.add_argument("--resources", default="")
    pwf.add_argument("--relations", default="")
    pwf.set_defaults(func=_cmd_wiki_add_faction)

    pwd = wsub.add_parser("diff", help="提取本章动态状态变更，放入待作者确认队列")
    pwd.add_argument("workspace")
    pwd.add_argument("--chapter", type=int, required=True)
    pwd.add_argument("--text", default=None, help="本章正文路径")
    pwd.add_argument("--import-file", default=None, help="导入 Gemini 返回的状态变更 JSON")
    pwd.set_defaults(func=_cmd_wiki_diff)

    pwcf = wsub.add_parser("confirm", help="查看或一键确认写入待定状态变更队列")
    pwcf.add_argument("workspace")
    pwcf.add_argument("--list", dest="list_only", action="store_true")
    pwcf.add_argument("--all", action="store_true", help="一键确认全部待定变更")
    pwcf.add_argument("--accept", default="")
    pwcf.add_argument("--reject", default="")
    pwcf.set_defaults(func=_cmd_wiki_confirm)

    pwr = wsub.add_parser("recall", help="按需召回本章细纲涉及的 Wiki 卡片与最近 3 章滑动窗口摘要")
    pwr.add_argument("workspace")
    pwr.add_argument("--query", required=True, help="本章细纲文本或文件路径")
    pwr.add_argument("--recent", type=int, default=3)
    pwr.add_argument("-o", "--output", default=None)
    pwr.set_defaults(func=_cmd_wiki_recall)

    # 2. outline
    p_ol = parent_subparsers.add_parser("outline", help="三层大纲、章纲 Scene 拆解、伏笔逾期板与双线时间轴")
    osub = p_ol.add_subparsers(dest="outline_cmd", required=True)

    pos = osub.add_parser("scenes", help="将本章目标拆解为 3~5 个具体场景 Scene 或导入拆解结果")
    pos.add_argument("workspace")
    pos.add_argument("--chapter", type=int, required=True)
    pos.add_argument("--goal", default="")
    pos.add_argument("--scenes", type=int, default=4)
    pos.add_argument("--import-file", default=None)
    pos.set_defaults(func=_cmd_outline_scene_plan)

    poh = osub.add_parser("hook", help="伏笔板管理：新增伏笔、标记回收、查看逾期未填坑提醒")
    poh.add_argument("workspace")
    poh.add_argument("--chapter", type=int, required=True)
    poh.add_argument("--summary", default="")
    poh.add_argument("--payoff", type=int, default=None, help="计划回收章节号")
    poh.add_argument("--resolve", default=None, help="标记为已回收的伏笔编号")
    poh.add_argument("--check-overdue", action="store_true")
    poh.set_defaults(func=_cmd_outline_hook)

    pot = osub.add_parser("timeline", help="登记双线时间轴（现实章节号 ↔ 剧情内时间）")
    pot.add_argument("workspace")
    pot.add_argument("--chapter", type=int, required=True)
    pot.add_argument("--in-story-time", required=True)
    pot.add_argument("--location", required=True)
    pot.add_argument("--event", required=True)
    pot.set_defaults(func=_cmd_outline_timeline)

    # 3. edit
    p_ed = parent_subparsers.add_parser("edit", help="强可控写作编辑器：分场景扩写、黄金三章、断章钩子、划词快捷指令、1-3章克隆与8大流派")
    esub = p_ed.add_subparsers(dest="edit_cmd", required=True)

    pes = esub.add_parser("scene", help="选中单个场景细纲分步扩写（支持调节画面感/对话/动作密度）")
    pes.add_argument("workspace")
    pes.add_argument("--chapter", type=int, required=True)
    pes.add_argument("--scene-id", required=True, help="场景编号，如 S1")
    pes.add_argument("--visual", type=int, default=3, choices=[1, 2, 3, 4, 5])
    pes.add_argument("--dialogue", type=int, default=3, choices=[1, 2, 3, 4, 5])
    pes.add_argument("--action", type=int, default=3, choices=[1, 2, 3, 4, 5])
    pes.add_argument("--genre", choices=list(GENRE_PRESETS.keys()), default=None)
    pes.add_argument("--prev-tail", default=None)
    pes.add_argument("-o", "--output", default=None)
    pes.set_defaults(func=_cmd_edit_scene_expand)

    pesh = esub.add_parser("shortcut", help="网文划词快捷指令：expand(扩写) / de-ai(去AI味) / amplify(情绪放大)")
    pesh.add_argument("--action", required=True, choices=["expand", "de-ai", "amplify"])
    pesh.add_argument("--text", required=True, help="选中文本或文件路径")
    pesh.add_argument("--words", type=int, default=500)
    pesh.add_argument("--emotion", choices=list(EMOTION_AMPLIFY_GUIDES.keys()), default="hype")
    pesh.add_argument("--style-hint", default="")
    pesh.add_argument("-o", "--output", default=None)
    pesh.set_defaults(func=_cmd_edit_shortcut)

    peg = esub.add_parser("golden-three", help="生成黄金三章开篇引导 Prompt")
    peg.add_argument("workspace")
    peg.add_argument("--chapter", type=int, default=1, choices=[1, 2, 3])
    peg.add_argument("--genre", choices=list(GENRE_PRESETS.keys()), default="xuanhuan")
    peg.add_argument("--golden-finger", default="")
    peg.add_argument("-o", "--output", default=None)
    peg.set_defaults(func=_cmd_edit_golden_three)

    peh = esub.add_parser("hooks", help="生成章末 3 版悬念卡点（断章钩子）Prompt")
    peh.add_argument("--text", required=True, help="本章正文路径")
    peh.add_argument("--next-hint", default="")
    peh.add_argument("-o", "--output", default=None)
    peh.set_defaults(func=_cmd_edit_hooks)

    pec = esub.add_parser("clone-author", help="1~3 章作者样章极速克隆文风与手机端短段排版习惯（零 API）")
    pec.add_argument("samples", nargs="+", help="1~3 份作者样章文件路径")
    pec.add_argument("-o", "--output", required=True, help="输出工作区目录")
    pec.add_argument("--style-name", default="作者自克隆文风")
    pec.add_argument("--genre", choices=list(GENRE_PRESETS.keys()), default=None)
    pec.set_defaults(func=_cmd_edit_clone_author)

    pegl = esub.add_parser("genres", help="列出内置 8 大网文流派节奏模板")
    pegl.set_defaults(func=_cmd_edit_genres)

    # 4. check
    p_ck = parent_subparsers.add_parser("check", help="交稿前离线综合体检：伤势/死亡/道具/闪现穿帮 + 手机端段落与闷水体检 + 平台敏感词合规自查")
    p_ck.add_argument("workspace")
    p_ck.add_argument("--text", required=True, help="待检章节文件路径")
    p_ck.add_argument("--platform", choices=["general", "qidian", "fanqie", "jjwxc"], default="general")
    p_ck.add_argument("--max-para", type=int, default=140, help="手机端超长段落预警字数线（默认 140）")
    p_ck.add_argument("--dry-window", type=int, default=1200, help="连续低冲突闷水预警字数线（默认 1200）")
    p_ck.add_argument("-o", "--output", default=None)
    p_ck.set_defaults(func=_cmd_check_all)

    # 5. toolbox
    p_tb = parent_subparsers.add_parser("toolbox", help="创作辅助工程配套：批量起名/标题党、章节快照回滚、平台发布友好导出")
    tsub = p_tb.add_subparsers(dest="toolbox_cmd", required=True)

    ptn = tsub.add_parser("names", help="离线批量起名（人名/宗门/功法/境界体系）")
    ptn.add_argument("--category", choices=["person", "faction", "skill", "tiers"], default="person")
    ptn.add_argument("--style", choices=["xianxia", "historical", "urban", "scifi"], default="xianxia")
    ptn.add_argument("--count", type=int, default=10)
    ptn.set_defaults(func=_cmd_toolbox_names)

    ptt = tsub.add_parser("titles", help="生成 6 版吸睛网文章节标题备选")
    ptt.add_argument("--chapter", type=int, required=True)
    ptt.add_argument("--keyword", required=True)
    ptt.add_argument("--conflict", default="")
    ptt.set_defaults(func=_cmd_toolbox_titles)

    pts = tsub.add_parser("snapshot", help="章节快照存档、列表与防误删一键回滚")
    pts.add_argument("workspace")
    pts.add_argument("--chapter", type=int, required=True)
    pts.add_argument("--text", default=None)
    pts.add_argument("--note", default="")
    pts.add_argument("--list", dest="list_only", action="store_true")
    pts.add_argument("--rollback", default=None, help="要回滚的快照 ID（如 snap_001）")
    pts.set_defaults(func=_cmd_toolbox_snapshot)

    ptp = tsub.add_parser("publish", help="一键去 Markdown/多余空行，导出网文平台后台发布友好 TXT 并精确计字")
    ptp.add_argument("input", help="源文件（.md 或 .txt）")
    ptp.add_argument("-o", "--output", required=True, help="导出发布用 TXT 路径")
    ptp.add_argument("--no-indent", action="store_true", help="取消首行全角双空格缩进")
    ptp.add_argument("--no-blank-line", action="store_true", help="段落间不留空行")
    ptp.set_defaults(func=_cmd_toolbox_publish)
