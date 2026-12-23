"""Zero-API Gemini Web / AI Studio relay packager."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from styleforge.models import (
    ArcDriftReport,
    Chapter,
    EntityBlocklist,
    SCENE_LABELS_ZH,
    SampledExcerpt,
)
from styleforge.prompts import build_map_prompt
from styleforge.sampler import sample_excerpts

TARGET_PRESETS: dict[str, dict[str, int]] = {
    "web": {
        "batch_chars": 16000,
        "target_total_chars": 64000,
        "excerpt_chars": 1200,
        "exemplars_per_batch": 4,
    },
    "aistudio": {
        "batch_chars": 55000,
        "target_total_chars": 110000,
        "excerpt_chars": 1400,
        "exemplars_per_batch": 6,
    },
}


def _partition_batches(
    excerpts: list[SampledExcerpt],
    batch_chars: int,
) -> list[list[SampledExcerpt]]:
    """Distribute excerpts into balanced batches keeping all 5 scene types mixed per batch."""
    if not excerpts:
        return []

    # Interleave by scene_type so each batch gets a rich mix of scenes
    by_scene: dict[str, list[SampledExcerpt]] = {}
    for ex in excerpts:
        by_scene.setdefault(ex.scene_type, []).append(ex)

    interleaved: list[SampledExcerpt] = []
    max_len = max(len(v) for v in by_scene.values())
    scene_keys = sorted(by_scene.keys())
    for i in range(max_len):
        for k in scene_keys:
            if i < len(by_scene[k]):
                interleaved.append(by_scene[k][i])

    batches: list[list[SampledExcerpt]] = []
    cur: list[SampledExcerpt] = []
    cur_chars = 0
    for ex in interleaved:
        if cur and cur_chars + ex.char_count > batch_chars:
            batches.append(cur)
            cur = [ex]
            cur_chars = ex.char_count
        else:
            cur.append(ex)
            cur_chars += ex.char_count
    if cur:
        batches.append(cur)
    return batches


def pack_web_relay(
    workspace: Path,
    target: str = "web",
    era: str = "mature",
    chapter_range: tuple[int, int] | None = None,
    style_name: str | None = None,
    target_total_chars: int | None = None,
    batch_chars: int | None = None,
) -> dict[str, Any]:
    """Sample excerpts from an analyzed workspace and pack ready-to-upload Gemini Web / AI Studio files."""
    if target not in TARGET_PRESETS:
        raise ValueError(f"不支持的目标平台 `{target}`，可选：{', '.join(TARGET_PRESETS)}")

    analysis_dir = workspace / "analysis"
    chapters_path = analysis_dir / "chapters.json"
    drift_path = analysis_dir / "stylometry_report.json"
    entities_path = analysis_dir / "entity_blocklist.json"

    if not chapters_path.exists() or not drift_path.exists():
        raise FileNotFoundError(
            f"工作目录 {workspace} 缺少分析结果，请先运行 `styleforge analyze <小说文件> -o {workspace}`。"
        )

    chapters = [Chapter.from_dict(c) for c in json.loads(chapters_path.read_text(encoding="utf-8"))]
    drift = ArcDriftReport.from_dict(json.loads(drift_path.read_text(encoding="utf-8")))
    blocklist = (
        EntityBlocklist.from_dict(json.loads(entities_path.read_text(encoding="utf-8")))
        if entities_path.exists()
        else EntityBlocklist()
    )

    preset = TARGET_PRESETS[target]
    eff_total = target_total_chars or preset["target_total_chars"]
    eff_batch = batch_chars or preset["batch_chars"]
    eff_style_name = style_name or f"{drift.novel_title}文风"

    excerpts = sample_excerpts(
        chapters=chapters,
        era=era,
        chapter_range=chapter_range,
        target_total_chars=eff_total,
        excerpt_chars=preset["excerpt_chars"],
    )
    batches = _partition_batches(excerpts, batch_chars=eff_batch)

    relay_dir = workspace / "relay"
    map_batches_dir = relay_dir / "map_batches"
    map_outputs_dir = relay_dir / "map_outputs"
    map_batches_dir.mkdir(parents=True, exist_ok=True)
    map_outputs_dir.mkdir(parents=True, exist_ok=True)

    # Clear stale batch files if re-packing
    for old in map_batches_dir.glob("map_batch_*.md"):
        old.unlink()

    blocked_preview = blocklist.all_blocked_terms()
    batch_files: list[str] = []
    for idx, batch in enumerate(batches, start=1):
        prompt_text = build_map_prompt(
            batch_id=idx,
            total_batches=len(batches),
            excerpts=batch,
            style_name=eff_style_name,
            blocked_preview=blocked_preview,
            exemplars_per_batch=preset["exemplars_per_batch"],
        )
        fname = f"map_batch_{idx:02d}.md"
        out_path = map_batches_dir / fname
        out_path.write_text(prompt_text, encoding="utf-8")
        batch_files.append(str(out_path))

    # Save sampled excerpts metadata for traceability
    (relay_dir / "sampled_excerpts.json").write_text(
        json.dumps([e.to_dict() for e in excerpts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    scene_counts: dict[str, int] = {}
    for ex in excerpts:
        scene_counts[ex.scene_type] = scene_counts.get(ex.scene_type, 0) + 1

    manifest = {
        "target": target,
        "era": era,
        "chapter_range": list(chapter_range) if chapter_range else None,
        "style_name": eff_style_name,
        "excerpt_count": len(excerpts),
        "total_sampled_chars": sum(e.char_count for e in excerpts),
        "batch_count": len(batches),
        "batch_files": batch_files,
        "scene_distribution": scene_counts,
    }
    (relay_dir / "pack_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    guide_md = _build_workflow_guide(
        workspace=workspace,
        target=target,
        style_name=eff_style_name,
        batch_count=len(batches),
        scene_counts=scene_counts,
    )
    (relay_dir / "WORKFLOW_GUIDE.md").write_text(guide_md, encoding="utf-8")

    return manifest


def _build_workflow_guide(
    workspace: Path,
    target: str,
    style_name: str,
    batch_count: int,
    scene_counts: dict[str, int],
) -> str:
    platform_label = "Gemini 网页版 (gemini.google.com)" if target == "web" else "Google AI Studio (aistudio.google.com)"
    scene_summary = "、".join(
        f"{SCENE_LABELS_ZH.get(k, k)} {v} 段" for k, v in sorted(scene_counts.items())
    )
    map_steps = "\n".join(
        f"   - 新开对话 → 上传或粘贴 `relay/map_batches/map_batch_{i:02d}.md` → 复制 Gemini 回复保存到 `relay/map_outputs/map_output_{i:02d}.md`"
        for i in range(1, batch_count + 1)
    )
    return f"""# 「{style_name}」零 API 网页接力提炼指南（适配：{platform_label}）

本目录已按成熟期加权抽样完成切片打包（共 **{batch_count}** 批；场景分布：{scene_summary}）。全程**无需任何 Gemini API Key**，按以下 4 步接力即可产出完整文风资产包与 Gemini Gems 知识库。

## 第 1 步：分批上传至 {platform_label} 执行 Map 提炼
建议每次**新开一个对话**（避免前后批次互相干扰，推荐选用 Gemini 2.5 Pro / 思考型模型）：
{map_steps}

> 提示：直接点输入框的「上传文件」把 `.md` 传给 Gemini，发送一句「请严格按附件要求执行并输出 JSON 代码块」即可，比手动复制几万字更稳！

## 第 2 步：本地一键汇总生成 Reduce 合成任务文件
保存完所有 `map_output_*.md` 后，在终端执行：
```bash
styleforge build-reduce "{workspace}"
```
程序会自动校验并合并所有批次的观察与逆向对照范文，生成 `relay/reduce_prompt_ready.md`。

## 第 3 步：上传 Reduce 文件，合成《文风圣经》
新开一个 Gemini 对话 → 上传 `relay/reduce_prompt_ready.md` → 发送「请严格按附件要求合成六维《文风圣经》Markdown」→ 将回复保存到：
- `relay/reduce_output.md`

## 第 4 步：导入资产包 & 一键导出 Gemini Gems 知识库
```bash
styleforge import "{workspace}" --style-name "{style_name}"
styleforge export-gems "{workspace}"
```
完成后：
- 打开 `gems_bundle/` 即可一键配置你的专属 **Gemini Gem**；
- 也可以随时使用 `styleforge compose` 离线检索同场景逆向范文写新故事，并用 `styleforge evaluate` 做离线文风质检与防串戏扫描！
"""
