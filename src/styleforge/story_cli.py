"""CLI subcommand group `styleforge story ...` for long-form story planning, branching, stance dialogue, session rotation, and 4-chapter editor audits."""

from __future__ import annotations

import argparse
from pathlib import Path

from styleforge.models import SCENE_TYPES
from styleforge.story_engine import (
    build_session_handoff,
    commit_chapter,
    compose_story_chapter,
    get_story_status,
    import_branches,
    import_canon_update,
    import_characters,
    import_editor_audit,
    import_worldbuild,
    init_story_project,
    pick_branch,
    prepare_branches,
    prepare_characters,
    prepare_editor_audit,
    prepare_worldbuild,
)


def _cmd_story_init(args: argparse.Namespace) -> int:
    cfg = init_story_project(
        workspace=Path(args.workspace),
        title=args.title,
        premise=args.premise,
        genre=args.genre,
        target_chapters=args.chapters,
        rotate_every=args.rotate_every,
        audit_every=args.audit_every,
    )
    print(f"✅ 已初始化长篇连载项目：《{cfg.title}》（题材：{cfg.genre}）")
    print(f"   - 每 {cfg.rotate_every} 章自动提醒换对话防吃书 | 每 {cfg.audit_every} 章触发资深编辑审校")
    print(f"\n👉 下一步生成世界观与故事大纲：\n   styleforge story worldbuild \"{args.workspace}\"")
    return 0


def _cmd_story_worldbuild(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.import_file:
        reply = Path(args.import_file).read_text(encoding="utf-8")
        wb_path, mo_path = import_worldbuild(ws, reply)
        print(f"✅ 已导入并拆分保存世界观与主线大纲：\n   - {wb_path}\n   - {mo_path}")
        print(f"\n👉 下一步生成人物小传与立场矩阵：\n   styleforge story characters \"{ws}\"")
        return 0

    prompt_path = prepare_worldbuild(ws)
    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend

        backend = GoogleGenAIBackend()
        reply = backend.generate(prompt_path.read_text(encoding="utf-8"), model=args.model, temperature=0.7)
        wb_path, mo_path = import_worldbuild(ws, reply)
        print(f"✅ 已通过 Gemini API 生成并保存世界观与主线大纲：\n   - {wb_path}\n   - {mo_path}")
        return 0

    print(f"✅ 已生成世界观与主线大纲 Prompt（零 API）：\n   {prompt_path}")
    print(
        f"\n👉 请将其发给 Gemini 网页版/AI Studio，将回复保存为 world_reply.md 后运行：\n"
        f"   styleforge story worldbuild \"{ws}\" --import-file world_reply.md"
    )
    return 0


def _cmd_story_characters(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.import_file:
        reply = Path(args.import_file).read_text(encoding="utf-8")
        chars = import_characters(ws, reply)
        names = "、".join(c.name for c in chars)
        print(f"✅ 已导入 {len(chars)} 位人物小传与立场矩阵：{names}")
        print(f"   - 存档：{ws / 'story' / 'characters.json'} & {ws / 'story' / 'characters.md'}")
        print(f"\n👉 下一步推演第 1 章的 3 条候选分支：\n   styleforge story branch \"{ws}\" --chapter 1")
        return 0

    prompt_path = prepare_characters(ws, character_count=args.count)
    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend

        backend = GoogleGenAIBackend()
        reply = backend.generate(prompt_path.read_text(encoding="utf-8"), model=args.model, temperature=0.6)
        chars = import_characters(ws, reply)
        names = "、".join(c.name for c in chars)
        print(f"✅ 已通过 Gemini API 生成并导入 {len(chars)} 位人物小传：{names}")
        return 0

    print(f"✅ 已生成人物小传与立场矩阵 Prompt（零 API）：\n   {prompt_path}")
    print(
        f"\n👉 请将其发给 Gemini 网页版/AI Studio，将回复保存为 chars_reply.md 后运行：\n"
        f"   styleforge story characters \"{ws}\" --import-file chars_reply.md"
    )
    return 0


def _cmd_story_branch(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    ch = args.chapter
    if args.import_file:
        reply = Path(args.import_file).read_text(encoding="utf-8")
        bset = import_branches(ws, ch, reply)
        print(f"✅ 已导入第 {ch} 章的 {len(bset.branches)} 条候选走向分支：")
        for b in bset.branches:
            print(f"   - [{b.option_id}] {b.title}（碰撞：{b.stance_collision[:45]}…）")
        print(f"   - 完整对比挑选单：{ws / 'story' / 'branches' / f'ch_{ch:03d}_branches.md'}")
        print(
            f"\n👉 请审阅后拍板选择走向：\n"
            f"   styleforge story pick-branch \"{ws}\" --chapter {ch} --choice A"
        )
        return 0

    prompt_path = prepare_branches(ws, chapter_num=ch, user_focus=args.focus or "")
    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend

        backend = GoogleGenAIBackend()
        reply = backend.generate(prompt_path.read_text(encoding="utf-8"), model=args.model, temperature=0.75)
        bset = import_branches(ws, ch, reply)
        print(f"✅ 已通过 Gemini API 生成第 {ch} 章的 {len(bset.branches)} 条候选分支：")
        for b in bset.branches:
            print(f"   - [{b.option_id}] {b.title} | 短期代价：{b.short_term_cost[:35]}")
        print(f"   - 完整对比挑选单：{ws / 'story' / 'branches' / f'ch_{ch:03d}_branches.md'}")
        print(f"\n👉 请挑选走向后再开写：\n   styleforge story pick-branch \"{ws}\" --chapter {ch} --choice A")
        return 0

    print(f"✅ 已生成第 {ch} 章分支推演 Prompt（零 API）：\n   {prompt_path}")
    print(
        f"\n👉 请发给 Gemini 网页版获取 A/B/C 分支，保存为 br{ch}.md 后运行：\n"
        f"   styleforge story branch \"{ws}\" --chapter {ch} --import-file br{ch}.md"
    )
    return 0


def _cmd_story_pick_branch(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    bset = pick_branch(
        workspace=ws,
        chapter_num=args.chapter,
        choice=args.choice,
        custom_adjustment=args.custom or "",
    )
    print(f"✅ 已锁定第 {args.chapter} 章剧情走向：分支 {bset.selected_option}")
    if bset.locked_cast:
        print(f"   - 本章核心出场立场人物：{'、'.join(bset.locked_cast)}")
    print(f"   - 定稿细纲：{ws / 'story' / 'chapters' / f'ch_{args.chapter:03d}_outline.md'}")
    print(
        f"\n👉 下一步组装带人物立场与文风范文的写作 Prompt：\n"
        f"   styleforge story write \"{ws}\" --chapter {args.chapter} --mode two-pass"
    )
    return 0


def _cmd_story_write(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    draft_text = ""
    if args.draft:
        p = Path(args.draft)
        draft_text = p.read_text(encoding="utf-8") if p.exists() else args.draft

    cast_list = [x.strip() for x in (args.cast or "").split(",") if x.strip()] or None
    composed = compose_story_chapter(
        workspace=ws,
        chapter_num=args.chapter,
        mode=args.mode,
        stage=args.stage,
        draft=draft_text,
        cast_names=cast_list,
        scene_type=args.scene,
        target_words=args.words,
        top_k=args.top_k,
    )

    for alert in composed["alerts"]:
        print(f"⚠️  {alert}")

    if args.api:
        from styleforge.evaluator import evaluate_text
        from styleforge.gemini_api import GoogleGenAIBackend
        from styleforge.prompts import build_gem_instructions, build_revision_prompt

        backend = GoogleGenAIBackend()
        pack = composed["pack"]
        sys_inst = build_gem_instructions(pack)

        if composed["stage"] == "stage1":
            s1_draft = backend.generate(composed["prompt"], model=args.draft_model, temperature=0.6)
            composed = compose_story_chapter(
                workspace=ws,
                chapter_num=args.chapter,
                mode="two-pass",
                stage="stage2",
                draft=s1_draft,
                cast_names=cast_list,
                scene_type=args.scene,
                target_words=args.words,
                top_k=args.top_k,
            )

        text = backend.generate(
            composed["prompt"],
            model=args.model,
            system_instruction=sys_inst,
            temperature=0.75,
        )
        rep = evaluate_text(text, pack=pack, threshold=args.threshold)
        if args.auto_revise and not rep.passed:
            rev_p = build_revision_prompt(text, rep, pack)
            text = backend.generate(rev_p, model=args.model, system_instruction=sys_inst, temperature=0.5)
            rep = evaluate_text(text, pack=pack, threshold=args.threshold)

        out_path = Path(args.output) if args.output else (ws / "story" / "chapters" / f"ch_{args.chapter:03d}.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text.strip() + "\n", encoding="utf-8")
        print(f"✅ 已通过 Gemini API 生成第 {args.chapter} 章：{out_path}")
        print(f"   - 立场出场人物：{'、'.join(composed['active_cast'])} | 质检分：{rep.overall_score:.1f}/100")
        return 0

    out_path = (
        Path(args.output)
        if args.output
        else (ws / "story" / "prompts" / f"ch_{args.chapter:03d}_{composed['stage']}_prompt.md")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(composed["prompt"], encoding="utf-8")
    refs = ", ".join(f"{r['id']}({r['scene_type']})" for r in composed["retrieved_exemplars"]) or "无"
    print(f"✅ 已组装第 {args.chapter} 章写作 Prompt（模式：{composed['mode']} | 阶段：{composed['stage']}）")
    print(f"   - 注入立场人物：{'、'.join(composed['active_cast']) or '全部'}")
    print(f"   - 离线 RAG 召回对照范文：{refs}")
    print(f"   - 输出文件：{out_path}")
    return 0


def _cmd_story_commit(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    ch = args.chapter

    if args.import_canon:
        reply = Path(args.import_canon).read_text(encoding="utf-8")
        res = import_canon_update(
            workspace=ws,
            chapter_num=ch,
            reply_text=reply,
            chapter_file=Path(args.text) if args.text else None,
        )
        print(f"✅ 第 {ch} 章《{res['record'].title}》事实账本与人物状态已入库！")
        if res["updated_characters"]:
            print(f"   - 已更新人物状态/情报：{'、'.join(res['updated_characters'])}")
        for alert in res["alerts"]:
            print(f"\n🔔 {alert}")
        return 0

    if not args.text:
        raise ValueError("入库章节请通过 --text 指定定稿正文文件路径，或通过 --import-canon 导入事实提取回复。")

    text = Path(args.text).read_text(encoding="utf-8")
    res = commit_chapter(ws, chapter_num=ch, chapter_text=text, title=args.title or "")

    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend

        backend = GoogleGenAIBackend()
        prompt = res["canon_prompt_path"].read_text(encoding="utf-8")
        reply = backend.generate(prompt, model=args.model, temperature=0.2)
        merged = import_canon_update(ws, chapter_num=ch, reply_text=reply, chapter_file=res["chapter_path"])
        print(f"✅ 第 {ch} 章已定稿并通过 API 自动更新权威事实账本！")
        for alert in merged["alerts"]:
            print(f"\n🔔 {alert}")
        return 0

    print(f"✅ 已存档第 {ch} 章正文：{res['chapter_path']}")
    print(f"   - 事实账本提取 Prompt：{res['canon_prompt_path']}")
    print(
        f"\n👉 请将该 Prompt 发给 Gemini 网页版，保存回复为 canon_{ch}.md 后运行：\n"
        f"   styleforge story commit \"{ws}\" --chapter {ch} --import-canon canon_{ch}.md"
    )
    return 0


def _cmd_story_handoff(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    out = build_session_handoff(ws, from_chapter=args.from_chapter)
    print(f"✅ 已生成「新对话防吃书交接包」：\n   {out}")
    print("\n👉 请在 Gemini 网页版/Gem 中新开一个干净对话，上传此文件作为第 1 条消息即可无缝衔接后续章节！")
    return 0


def _cmd_story_audit(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    if args.import_file:
        reply = Path(args.import_file).read_text(encoding="utf-8")
        res = import_editor_audit(ws, reply)
        rep = res["report"]
        print(f"✅ 已导入资深编辑审校报告（第 {rep.chapter_start}~{rep.chapter_end} 章），共检出 {len(rep.issues)} 处问题")
        print(f"   - 审校报告：{res['report_md_path']}")
        if res["fix_prompts"]:
            print("   - 已自动生成逐章外科手术式返修 Prompt：")
            for ch_num, fpath in res["fix_prompts"].items():
                print(f"     · 第 {ch_num} 章：{fpath}")
        print(
            f"\n👉 返修完毕后，建议执行换对话防吃书：\n"
            f"   styleforge story handoff \"{ws}\" --from-chapter {rep.chapter_end + 1}"
        )
        return 0

    prompt_path, start, end = prepare_editor_audit(ws, chapter_start=args.start, chapter_end=args.end)
    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend

        backend = GoogleGenAIBackend()
        reply = backend.generate(prompt_path.read_text(encoding="utf-8"), model=args.model, temperature=0.3)
        res = import_editor_audit(ws, reply)
        print(f"✅ 已通过 Gemini API 完成第 {start}~{end} 章资深编辑审校，检出 {len(res['report'].issues)} 处问题")
        print(f"   - 审校报告：{res['report_md_path']}")
        for ch_num, fpath in res["fix_prompts"].items():
            print(f"   - 第 {ch_num} 章返修 Prompt：{fpath}")
        return 0

    print(f"✅ 已打包第 {start}~{end} 章资深编辑审校 Prompt（零 API）：\n   {prompt_path}")
    print(
        f"\n👉 请新开一个干净的 Gemini 对话（避免作者视角的思维惯性），上传该文件，保存回复为 audit_{start}_{end}.md 后运行：\n"
        f"   styleforge story audit \"{ws}\" --import-file audit_{start}_{end}.md"
    )
    return 0


def _cmd_story_status(args: argparse.Namespace) -> int:
    st = get_story_status(Path(args.workspace))
    print(f"📖 《{st['title']}》（{st['genre']}）连载进度面板")
    print(f"   - 世界观/大纲：{'✅ 已就绪' if st['has_world_bible'] and st['has_main_outline'] else '⏳ 待生成'}")
    print(f"   - 人物小传立场卡：{st['character_count']} 位")
    print(f"   - 已定稿入库章节：{st['committed_chapters']} / {st['target_chapters']} 章")
    print(f"   - 权威事实账本：{st['active_facts']} 条有效事实 | {st['open_hooks']} 条未回收伏笔")
    print(
        f"   - 上次编辑审校：第 {st['last_audited_chapter']} 章（每 {st['audit_every']} 章审一次） | "
        f"上次换对话：第 {st['last_rotated_after_chapter']} 章后（每 {st['rotate_every']} 章换一次）"
    )
    if st["alerts"]:
        print("\n🔔 当前待办提醒：")
        for a in st["alerts"]:
            print(f"   - {a}")
    return 0


def register_story_subcommands(parent_subparsers: argparse._SubParsersAction) -> None:
    """Attach the `story` subcommand group to the main CLI parser."""
    p_story = parent_subparsers.add_parser(
        "story",
        help="长篇新故事连载引擎：世界观大纲、人物立场小传、写前分支挑选、定期换对话防吃书、每4章资深编辑审校",
    )
    sub = p_story.add_subparsers(dest="story_command", required=True)

    # story init
    p_init = sub.add_parser("init", help="初始化新故事连载项目")
    p_init.add_argument("workspace", help="工作区目录")
    p_init.add_argument("--title", required=True, help="新书书名")
    p_init.add_argument("--premise", required=True, help="一句话或一段核心创意种子")
    p_init.add_argument("--genre", default="权谋/悬疑/群像", help="题材与基调")
    p_init.add_argument("--chapters", type=int, default=40, help="计划总章数（默认 40）")
    p_init.add_argument("--rotate-every", type=int, default=4, help="每写几章提醒换新对话防吃书（默认 4）")
    p_init.add_argument("--audit-every", type=int, default=4, help="每写几章触发资深编辑审校（默认 4）")
    p_init.set_defaults(func=_cmd_story_init)

    # story worldbuild
    p_wb = sub.add_parser("worldbuild", help="生成或导入原创《世界观圣经》与《主线大纲》")
    p_wb.add_argument("workspace", help="工作区目录")
    p_wb.add_argument("--import-file", default=None, help="导入 Gemini 网页版生成的世界观大纲回复文件")
    p_wb.add_argument("--api", action="store_true", help="直接调用 Gemini API 生成并入库")
    p_wb.add_argument("--model", default="gemini-2.5-pro", help="API 模型")
    p_wb.set_defaults(func=_cmd_story_worldbuild)

    # story characters
    p_ch = sub.add_parser("characters", help="生成或导入人物小传与「立场-话术-信息差」矩阵")
    p_ch.add_argument("workspace", help="工作区目录")
    p_ch.add_argument("--count", type=int, default=6, help="核心人物数量（默认 6）")
    p_ch.add_argument("--import-file", default=None, help="导入 Gemini 网页版生成的人物小传 JSON 回复")
    p_ch.add_argument("--api", action="store_true", help="直接调用 Gemini API 生成并入库")
    p_ch.add_argument("--model", default="gemini-2.5-pro", help="API 模型")
    p_ch.set_defaults(func=_cmd_story_characters)

    # story branch
    p_br = sub.add_parser("branch", help="写前为第 N 章生成或导入 3 条差异化剧情分支（A/B/C）供挑选")
    p_br.add_argument("workspace", help="工作区目录")
    p_br.add_argument("--chapter", type=int, required=True, help="目标章节号")
    p_br.add_argument("--focus", default="", help="你希望本章侧重的看点或走向提示")
    p_br.add_argument("--import-file", default=None, help="导入 Gemini 网页版生成的分支 JSON 回复")
    p_br.add_argument("--api", action="store_true", help="直接调用 Gemini API 生成分支")
    p_br.add_argument("--model", default="gemini-2.5-pro", help="API 模型")
    p_br.set_defaults(func=_cmd_story_branch)

    # story pick-branch
    p_pb = sub.add_parser("pick-branch", help="拍板挑选第 N 章的走向分支（A/B/C 或 CUSTOM 混合微调）")
    p_pb.add_argument("workspace", help="工作区目录")
    p_pb.add_argument("--chapter", type=int, required=True, help="目标章节号")
    p_pb.add_argument("--choice", required=True, help="选中的分支编号（A / B / C / CUSTOM）")
    p_pb.add_argument("--custom", default="", help="可选：在所选分支上追加的个人微调或混合指令")
    p_pb.set_defaults(func=_cmd_story_pick_branch)

    # story write
    p_wr = sub.add_parser("write", help="结合已选分支 + 人物立场矩阵 + 事实账本 + 离线文风 RAG 组装本章写作 Prompt")
    p_wr.add_argument("workspace", help="工作区目录")
    p_wr.add_argument("--chapter", type=int, required=True, help="目标章节号")
    p_wr.add_argument("--mode", choices=["two-pass", "single-pass"], default="two-pass", help="写作模式")
    p_wr.add_argument("--stage", choices=["auto", "stage1", "stage2"], default="auto", help="两阶段模式下的阶段")
    p_wr.add_argument("--draft", default=None, help="阶段一平实草稿路径或文本")
    p_wr.add_argument("--cast", default="", help="手动指定出场人物（逗号分隔，默认自动从分支提取）")
    p_wr.add_argument("--scene", choices=list(SCENE_TYPES), default=None, help="场景类型")
    p_wr.add_argument("--words", type=int, default=2200, help="目标字数")
    p_wr.add_argument("--top-k", type=int, default=3, help="召回对照范文数量")
    p_wr.add_argument("-o", "--output", default=None, help="输出文件路径")
    p_wr.add_argument("--api", action="store_true", help="通过 Gemini API 直接生成正文")
    p_wr.add_argument("--model", default="gemini-2.5-pro", help="API 主写作模型")
    p_wr.add_argument("--draft-model", default="gemini-2.5-flash", help="API 阶段一骨架模型")
    p_wr.add_argument("--auto-revise", action="store_true", default=True, help="API 模式未过门禁自动精修")
    p_wr.add_argument("--threshold", type=float, default=80.0, help="质检门禁分数线")
    p_wr.set_defaults(func=_cmd_story_write)

    # story commit
    p_cm = sub.add_parser("commit", help="定稿存档第 N 章并更新权威事实账本与人物最新状态（满4章自动提醒审校与换对话）")
    p_cm.add_argument("workspace", help="工作区目录")
    p_cm.add_argument("--chapter", type=int, required=True, help="章节号")
    p_cm.add_argument("--text", default=None, help="定稿正文文件路径")
    p_cm.add_argument("--title", default="", help="本章标题")
    p_cm.add_argument("--import-canon", default=None, help="导入 Gemini 网页版返回的事实账本 JSON 回复")
    p_cm.add_argument("--api", action="store_true", help="通过 API 自动提取并入库事实账本")
    p_cm.add_argument("--model", default="gemini-2.5-flash", help="API 提取模型")
    p_cm.set_defaults(func=_cmd_story_commit)

    # story handoff
    p_ho = sub.add_parser("handoff", help="生成「新对话防吃书交接包」（定期换新对话时上传给 Gemini，防止上下文过长吃书）")
    p_ho.add_argument("workspace", help="工作区目录")
    p_ho.add_argument("--from-chapter", type=int, default=None, help="新对话起始章节号（默认下一章）")
    p_ho.set_defaults(func=_cmd_story_handoff)

    # story audit
    p_au = sub.add_parser("audit", help="每 4 章资深编辑审校：核查逻辑矛盾、吃书、信息差穿帮与人物 OOC，生成逐章返修 Prompt")
    p_au.add_argument("workspace", help="工作区目录")
    p_au.add_argument("--start", type=int, default=None, help="审校起始章（默认上次审校后的下一章）")
    p_au.add_argument("--end", type=int, default=None, help="审校结束章（默认往后 4 章）")
    p_au.add_argument("--import-file", default=None, help="导入 Gemini 网页版主编审校 JSON 回复并自动生成逐章返修 Prompt")
    p_au.add_argument("--api", action="store_true", help="通过 Gemini API 执行审校并生成返修 Prompt")
    p_au.add_argument("--model", default="gemini-2.5-pro", help="API 主编模型")
    p_au.set_defaults(func=_cmd_story_audit)

    # story status
    p_st = sub.add_parser("status", help="查看新书连载进度、事实账本与换对话/4章审校待办提醒")
    p_st.add_argument("workspace", help="工作区目录")
    p_st.set_defaults(func=_cmd_story_status)
