"""Command-line interface for StyleForge (`styleforge` / `python -m styleforge`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from styleforge.composer import compose_writing_prompt
from styleforge.entities import extract_entity_blocklist
from styleforge.evaluator import evaluate_text, format_evaluation_markdown
from styleforge.exporter import export_gems_bundle
from styleforge.importer import build_reduce_bundle, import_web_outputs, load_asset_pack
from styleforge.ingest import load_novel
from styleforge.models import SCENE_LABELS_ZH, SCENE_TYPES
from styleforge.packager import pack_web_relay
from styleforge.prompts import build_revision_prompt
from styleforge.story_cli import register_story_subcommands
from styleforge.stylometry import analyze_novel_arc_drift, format_stylometry_markdown
from styleforge.workbench_cli import register_workbench_subcommands


def _parse_chapter_range(raw: str | None) -> tuple[int, int] | None:
    if not raw:
        return None
    parts = raw.replace("：", ":").replace("~", "-").split("-")
    if len(parts) != 2:
        raise ValueError(f"章节区间格式应为 `起始-结束`（例如 200-500），收到：{raw}")
    start, end = int(parts[0].strip()), int(parts[1].strip())
    if start > end or start < 1:
        raise ValueError(f"无效章节区间：{start}-{end}")
    return start, end


def run_analyze(novel_path: Path, workspace: Path) -> dict[str, object]:
    """Execute Step 1: full-book ingestion, entity extraction, stylometry, and arc drift."""
    title, chapters, fmt_info = load_novel(novel_path)
    if not chapters:
        raise ValueError(f"未能从 {novel_path} 解析出有效正文内容。")

    blocklist = extract_entity_blocklist(chapters)
    exclude_terms = set(blocklist.all_blocked_terms())
    drift_report = analyze_novel_arc_drift(
        novel_title=title,
        source_path=str(novel_path.resolve()),
        chapters=chapters,
        exclude_terms=exclude_terms,
    )

    analysis_dir = workspace / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    (analysis_dir / "chapters.json").write_text(
        json.dumps([c.to_dict() for c in chapters], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (analysis_dir / "entity_blocklist.json").write_text(
        json.dumps(blocklist.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (analysis_dir / "stylometry_report.json").write_text(
        json.dumps(drift_report.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_md = format_stylometry_markdown(drift_report)
    (analysis_dir / "stylometry_report.md").write_text(report_md, encoding="utf-8")

    return {
        "title": title,
        "format": fmt_info,
        "chapter_count": len(chapters),
        "cjk_chars": drift_report.overall_metrics.cjk_chars,
        "drift_score": drift_report.drift_score,
        "character_count": len(blocklist.character_names),
        "world_term_count": len(blocklist.world_terms),
        "report_md_path": analysis_dir / "stylometry_report.md",
    }


def _cmd_analyze(args: argparse.Namespace) -> int:
    res = run_analyze(Path(args.novel), Path(args.output))
    print(f"✅ 已完成《{res['title']}》全量量化分析（格式：{res['format']}）")
    print(f"   - 总章节：{res['chapter_count']} 章 | 总汉字：{res['cjk_chars']:,} 字")
    print(f"   - 前后期文风演变指数：{res['drift_score']} / 100")
    print(
        f"   - 自动提取防串戏专名：人名 {res['character_count']} 个，世界观/专词 {res['world_term_count']} 个"
    )
    print(f"   - 报告位置：{res['report_md_path']}")
    print(f"\n👉 下一步（零 API 网页接力）：\n   styleforge pack \"{args.output}\" --target web")
    return 0


def _cmd_pack(args: argparse.Namespace) -> int:
    ch_range = _parse_chapter_range(args.chapters)
    manifest = pack_web_relay(
        workspace=Path(args.workspace),
        target=args.target,
        era=args.era,
        chapter_range=ch_range,
        style_name=args.style_name,
        target_total_chars=args.total_chars,
        batch_chars=args.batch_chars,
    )
    print(f"✅ 已完成零 API 网页接力切片打包（适配：{manifest['target']} | 时期策略：{manifest['era']}）")
    print(
        f"   - 精选片段：{manifest['excerpt_count']} 段（合计 {manifest['total_sampled_chars']:,} 汉字）→ 打包为 {manifest['batch_count']} 个批次文件"
    )
    dist = "、".join(
        f"{SCENE_LABELS_ZH.get(k, k)}:{v}" for k, v in sorted(manifest["scene_distribution"].items())
    )
    print(f"   - 场景覆盖：{dist}")
    print(f"   - 操作指南：{Path(args.workspace) / 'relay' / 'WORKFLOW_GUIDE.md'}")
    return 0


def _cmd_build_reduce(args: argparse.Namespace) -> int:
    out_path = build_reduce_bundle(
        workspace=Path(args.workspace),
        map_dir=Path(args.map_dir) if args.map_dir else None,
        style_name=args.style_name,
    )
    print(f"✅ 已合并所有 Map 批次回复，生成 Reduce 合成任务文件：\n   {out_path}")
    print(
        f"\n👉 下一步：将该文件上传至 Gemini 网页版/AI Studio，把回复保存为 "
        f"`{Path(args.workspace) / 'relay' / 'reduce_output.md'}`，然后运行：\n"
        f"   styleforge import \"{args.workspace}\""
    )
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    pack = import_web_outputs(
        workspace=Path(args.workspace),
        map_dir=Path(args.map_dir) if args.map_dir else None,
        reduce_file=Path(args.reduce_file) if args.reduce_file else None,
        style_name=args.style_name,
        target_era=args.era,
    )
    print(f"✅ 已成功导入并构建文风资产包：「{pack.style_name}」")
    print(
        f"   - 逆向对照范文：{len(pack.exemplars)} 组 | 观察条数：{len(pack.map_observations)} | 禁词总数：{len(pack.entity_blocklist.all_blocked_terms())}"
    )
    print(f"   - 资产包位置：{Path(args.workspace) / 'assets' / 'style_asset_pack.json'}")
    print(f"\n👉 下一步一键导出 Gemini Gems 知识库：\n   styleforge export-gems \"{args.workspace}\"")
    return 0


def _cmd_export_gems(args: argparse.Namespace) -> int:
    files = export_gems_bundle(
        workspace=Path(args.workspace),
        output_dir=Path(args.output) if args.output else None,
    )
    out_dir = files["instructions"].parent
    print(f"✅ 已导出 Gemini Gems / AI Studio 知识库资产包：{out_dir}")
    for key, p in files.items():
        print(f"   - {p.name} ({key})")
    return 0


def _read_optional_file(path_str: str | None) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    if p.exists():
        return p.read_text(encoding="utf-8")
    return path_str


def _cmd_compose(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace)
    outline_text = _read_optional_file(args.outline)
    draft_text = _read_optional_file(args.draft)
    context_text = _read_optional_file(args.context)

    if args.api:
        from styleforge.gemini_api import GoogleGenAIBackend, generate_with_api

        backend = GoogleGenAIBackend()
        res = generate_with_api(
            workspace=workspace,
            backend=backend,
            mode=args.mode,
            outline=outline_text,
            draft=draft_text,
            scene_type=args.scene,
            target_words=args.words,
            top_k=args.top_k,
            story_context=context_text,
            model=args.model,
            draft_model=args.draft_model,
            use_cache=args.use_cache,
            auto_revise=args.auto_revise,
            threshold=args.threshold,
            run_llm_judge=args.judge,
        )
        out_path = Path(args.output) if args.output else (workspace / "outputs" / "generated_chapter.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(res["final_text"], encoding="utf-8")
        rep = res["final_report"]
        print(f"✅ 已通过 Gemini API 生成新故事章节：{out_path}")
        print(
            f"   - 场景：{res['scene_type']} | 综合还原分：{rep.overall_score:.1f}/100"
            + (f"（初稿 {res['initial_score']:.1f} → 自动精修后 {rep.overall_score:.1f}）" if res["revised"] else "")
        )
        return 0

    composed = compose_writing_prompt(
        workspace=workspace,
        mode=args.mode,
        outline=outline_text,
        draft=draft_text,
        scene_type=args.scene,
        target_words=args.words,
        top_k=args.top_k,
        story_context=context_text,
        stage=args.stage,
    )
    out_path = (
        Path(args.output)
        if args.output
        else (workspace / "prompts" / f"compose_{composed['stage']}.md")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(composed["prompt"], encoding="utf-8")

    refs = ", ".join(f"{r['id']}({r['scene_type']})" for r in composed["retrieved_exemplars"]) or "无"
    print(f"✅ 已组装写作提示词（模式：{composed['mode']} | 阶段：{composed['stage']} | 场景：{composed['scene_type']}）")
    print(f"   - 离线 RAG 召回对照范文：{refs}")
    print(f"   - 输出文件：{out_path}")
    if composed["stage"] == "stage1":
        print(
            "\n👉 两阶段提示：请将上述提示词发给 Gemini 网页版得到「平实草稿」并保存为 draft.txt，\n"
            f"   随后运行 `styleforge compose \"{workspace}\" --mode two-pass --draft draft.txt` 生成阶段二精修提示词。"
        )
    else:
        print(
            "\n👉 下一步：将该提示词复制/上传给你的 Gemini Gem 或 AI Studio 生成正文，\n"
            f"   生成后运行 `styleforge evaluate \"{workspace}\" --text 正文.txt` 做离线质检！"
        )
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace)
    pack = load_asset_pack(workspace)
    text_path = Path(args.text)
    if not text_path.exists():
        raise FileNotFoundError(f"未找到待测文本文件：{text_path}")
    text = text_path.read_text(encoding="utf-8")

    allow_set = {
        t.strip() for t in (args.allow_terms or "").split(",") if t.strip()
    }
    report = evaluate_text(text, pack=pack, threshold=args.threshold, allow_terms=allow_set)

    if args.api_judge:
        from styleforge.gemini_api import GoogleGenAIBackend, run_llm_judge_on_text

        backend = GoogleGenAIBackend()
        report.llm_judge_notes = run_llm_judge_on_text(workspace, text, backend, model=args.model)

    report_md = format_evaluation_markdown(report, pack)
    report_out = Path(args.output) if args.output else (workspace / "evaluations" / f"{text_path.stem}_eval.md")
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(report_md, encoding="utf-8")

    rev_prompt = build_revision_prompt(text, report, pack)
    rev_out = (
        Path(args.revision_out)
        if args.revision_out
        else (workspace / "evaluations" / f"{text_path.stem}_revision_prompt.md")
    )
    rev_out.parent.mkdir(parents=True, exist_ok=True)
    rev_out.write_text(rev_prompt, encoding="utf-8")

    status = "✅ 通过" if report.passed else "⚠️ 未通过"
    print(f"{status} | 综合还原分：{report.overall_score:.1f}/100（节奏 {report.rhythm_score:.1f}/50 | 防串戏 {report.anti_bleed_score:.1f}/25 | 去AI味 {report.anti_ai_score:.1f}/25）")
    print(f"   - 串戏命中：{len(report.entity_leaks)} 项 | AI 套话告警：{len(report.ai_cliches)} 项")
    print(f"   - 质检报告：{report_out}")
    print(f"   - 精准修稿 Prompt（可直接回喂 Gemini 网页版）：{rev_out}")

    if args.auto_revise and not report.passed:
        from styleforge.gemini_api import GoogleGenAIBackend
        from styleforge.prompts import build_gem_instructions

        backend = GoogleGenAIBackend()
        revised_text = backend.generate(
            prompt=rev_prompt,
            model=args.model,
            system_instruction=build_gem_instructions(pack),
            temperature=0.5,
        )
        new_report = evaluate_text(revised_text, pack=pack, threshold=args.threshold, allow_terms=allow_set)
        revised_path = report_out.parent / f"{text_path.stem}_revised.md"
        revised_path.write_text(revised_text, encoding="utf-8")
        print(
            f"   - ✨ 已通过 API 完成自动精修：{revised_path}（分数 {report.overall_score:.1f} → {new_report.overall_score:.1f}）"
        )
    return 0


def _cmd_run_api(args: argparse.Namespace) -> int:
    from styleforge.gemini_api import GoogleGenAIBackend, run_api_extraction

    workspace = Path(args.output)
    run_analyze(Path(args.novel), workspace)
    backend = GoogleGenAIBackend()
    pack = run_api_extraction(
        workspace=workspace,
        backend=backend,
        target=args.target,
        era=args.era,
        chapter_range=_parse_chapter_range(args.chapters),
        style_name=args.style_name,
        map_model=args.map_model,
        reduce_model=args.reduce_model,
        build_embeddings=not args.no_embeddings,
    )
    print(f"✅ API 一键全自动提炼完成：「{pack.style_name}」（范文 {len(pack.exemplars)} 组）")
    print(f"   - 资产包：{workspace / 'assets' / 'style_asset_pack.json'}")
    print(f"   - Gems 包：{workspace / 'gems_bundle'}")
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    from styleforge.web_server import create_server

    ws = Path(args.workspace)
    server = create_server(ws, host=args.host, port=args.port, demo=args.demo)
    url = f"http://{args.host}:{args.port}"
    print(f"🖋️  StyleForge Studio 本地可视化网文工作台已启动：{url}")
    print(f"   - 当前工作区：{ws.resolve()}")
    print("   - 按 Ctrl+C 停止服务")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 已关闭 StyleForge Studio。")
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="styleforge",
        description="StyleForge：200万字中文小说文风提炼与 Gemini 调用工具链（默认零 API 网页接力，支持可选 API 自动化）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # analyze
    p_an = sub.add_parser("analyze", help="本地全量解析小说，输出量化文风演变报告与防串戏实体词表（零 API）")
    p_an.add_argument("novel", help="小说路径（支持 TXT/EPUB/MD 或分章目录）")
    p_an.add_argument("-o", "--output", required=True, help="工作区输出目录")
    p_an.set_defaults(func=_cmd_analyze)

    # pack
    p_pk = sub.add_parser("pack", help="成熟期加权分层抽样，打包零 API 网页接力 Map 批次文件")
    p_pk.add_argument("workspace", help="工作区目录（已运行 analyze）")
    p_pk.add_argument("--target", choices=["web", "aistudio"], default="web", help="目标平台切片规格（默认 web）")
    p_pk.add_argument("--era", choices=["mature", "uniform", "early", "late"], default="mature", help="抽样时期策略（默认 mature 成熟期）")
    p_pk.add_argument("--chapters", default=None, help="手动指定章节区间，如 200-500")
    p_pk.add_argument("--style-name", default=None, help="自定义文风名称")
    p_pk.add_argument("--total-chars", type=int, default=None, help="覆盖抽样总字数预算")
    p_pk.add_argument("--batch-chars", type=int, default=None, help="覆盖单批字数上限")
    p_pk.set_defaults(func=_cmd_pack)

    # build-reduce
    p_br = sub.add_parser("build-reduce", help="汇总所有 Map 网页回复与本地量化报告，生成一键 Reduce 提示词文件")
    p_br.add_argument("workspace", help="工作区目录")
    p_br.add_argument("--map-dir", default=None, help="Map 回复目录（默认 <workspace>/relay/map_outputs）")
    p_br.add_argument("--style-name", default=None, help="自定义文风名称")
    p_br.set_defaults(func=_cmd_build_reduce)

    # import
    p_im = sub.add_parser("import", help="导入并校验 Gemini 网页版回复，构建标准化文风资产包与离线 RAG")
    p_im.add_argument("workspace", help="工作区目录")
    p_im.add_argument("--map-dir", default=None, help="Map 回复目录")
    p_im.add_argument("--reduce-file", default=None, help="Reduce 回复文件（默认 <workspace>/relay/reduce_output.md）")
    p_im.add_argument("--style-name", default=None, help="自定义文风名称")
    p_im.add_argument("--era", choices=["mature", "overall"], default="mature", help="量化基线采用成熟期还是全书均值")
    p_im.set_defaults(func=_cmd_import)

    # export-gems
    p_ex = sub.add_parser("export-gems", help="一键导出 Gemini Gems / AI Studio 5 文件知识库资产包")
    p_ex.add_argument("workspace", help="工作区目录")
    p_ex.add_argument("-o", "--output", default=None, help="导出目录（默认 <workspace>/gems_bundle）")
    p_ex.set_defaults(func=_cmd_export_gems)

    # compose
    p_cp = sub.add_parser("compose", help="离线场景 RAG 召回逆向对照范文，组装单/双阶段新故事写作 Prompt（可选 --api 直出）")
    p_cp.add_argument("workspace", help="工作区目录")
    p_cp.add_argument("--mode", choices=["two-pass", "single-pass"], default="two-pass", help="写作模式（默认 two-pass 两阶段精修）")
    p_cp.add_argument("--stage", choices=["auto", "stage1", "stage2"], default="auto", help="两阶段模式下的具体阶段")
    p_cp.add_argument("--outline", default=None, help="新故事细纲文件路径或直接文本")
    p_cp.add_argument("--draft", default=None, help="两阶段模式下阶段一生成的平实草稿文件路径或文本")
    p_cp.add_argument("--context", default=None, help="新故事前文摘要/人设文件")
    p_cp.add_argument("--scene", choices=list(SCENE_TYPES), default=None, help="手动指定场景类型（不填则自动识别）")
    p_cp.add_argument("--words", type=int, default=2000, help="目标字数（默认 2000）")
    p_cp.add_argument("--top-k", type=int, default=3, help="检索对照范文数量（默认 3）")
    p_cp.add_argument("-o", "--output", default=None, help="输出提示词或正文路径")
    p_cp.add_argument("--api", action="store_true", help="使用 GEMINI_API_KEY 直接调用 API 生成正文")
    p_cp.add_argument("--model", default="gemini-2.5-pro", help="API 精修/主写作模型")
    p_cp.add_argument("--draft-model", default="gemini-2.5-flash", help="API 两阶段模式下的阶段一骨架模型")
    p_cp.add_argument("--use-cache", action="store_true", help="开启 Gemini Context Caching（连载多章推荐）")
    p_cp.add_argument("--auto-revise", action="store_true", default=True, help="API 模式下未过门禁自动精修一轮")
    p_cp.add_argument("--no-auto-revise", dest="auto_revise", action="store_false", help="关闭 API 自动精修")
    p_cp.add_argument("--threshold", type=float, default=80.0, help="质检门禁分数阈值（默认 80）")
    p_cp.add_argument("--judge", action="store_true", help="API 模式下追加 LLM 盲测评审")
    p_cp.set_defaults(func=_cmd_compose)

    # evaluate
    p_ev = sub.add_parser("evaluate", help="离线质检门禁：量化节奏打分 + 防串戏扫描 + 去 AI 味检测 + 自动生成修稿 Prompt")
    p_ev.add_argument("workspace", help="工作区目录")
    p_ev.add_argument("--text", required=True, help="待测生成章节文本路径")
    p_ev.add_argument("--threshold", type=float, default=80.0, help="门禁通过分数线（默认 80）")
    p_ev.add_argument("--allow-terms", default="", help="逗号分隔的白名单词（新故事恰好也用到的词）")
    p_ev.add_argument("-o", "--output", default=None, help="质检报告输出路径")
    p_ev.add_argument("--revision-out", default=None, help="精准修稿 Prompt 输出路径")
    p_ev.add_argument("--api-judge", action="store_true", help="追加调用 Gemini API 做 LLM 盲测评审")
    p_ev.add_argument("--auto-revise", action="store_true", help="若未通过门禁，调用 Gemini API 自动精修一轮")
    p_ev.add_argument("--model", default="gemini-2.5-pro", help="可选 API 评审/修稿模型")
    p_ev.set_defaults(func=_cmd_evaluate)

    # run-api
    p_ra = sub.add_parser("run-api", help="（可选）使用 GEMINI_API_KEY 一键全自动完成分析、Map-Reduce 提炼、向量构建与 Gems 导出")
    p_ra.add_argument("novel", help="小说路径（TXT/EPUB/目录）")
    p_ra.add_argument("-o", "--output", required=True, help="工作区输出目录")
    p_ra.add_argument("--target", choices=["web", "aistudio"], default="aistudio", help="切片批次规格（默认 aistudio）")
    p_ra.add_argument("--era", choices=["mature", "uniform", "early", "late"], default="mature", help="抽样时期策略")
    p_ra.add_argument("--chapters", default=None, help="手动指定章节区间，如 200-500")
    p_ra.add_argument("--style-name", default=None, help="自定义文风名称")
    p_ra.add_argument("--map-model", default="gemini-2.5-flash", help="Map 阶段模型（默认 gemini-2.5-flash）")
    p_ra.add_argument("--reduce-model", default="gemini-2.5-pro", help="Reduce 阶段模型（默认 gemini-2.5-pro）")
    p_ra.add_argument("--no-embeddings", action="store_true", help="跳过 Gemini Embedding 向量构建")
    p_ra.set_defaults(func=_cmd_run_api)

    # web (local Scrivener-like visual workbench UI)
    p_web = sub.add_parser("web", help="启动本地可视化网文写作工作台（类 Scrivener 三栏编辑器、Wiki 侧栏、三层大纲树、划词指令与分支挑选）")
    p_web.add_argument("workspace", help="工作区目录（空目录可配合 --demo 体验完整示例项目）")
    p_web.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    p_web.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    p_web.add_argument("--demo", action="store_true", help="若工作区为空，自动注入完整示例小说（人物/Wiki/分支/大纲）便于立即体验")
    p_web.set_defaults(func=_cmd_web)

    # story (long-form serialization engine)
    register_story_subcommands(sub)

    # web-novel creation workbench (wiki, outline, edit, check, toolbox)
    register_workbench_subcommands(sub)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"❌ 执行失败：{exc}", file=sys.stderr)
        return 1
