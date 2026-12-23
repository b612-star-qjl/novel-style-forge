"""Parser and validator for importing Gemini Web / AI Studio Map & Reduce outputs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from styleforge.models import (
    ArcDriftReport,
    EntityBlocklist,
    ExemplarPair,
    SCENE_TYPES,
    StyleAssetPack,
)
from styleforge.prompts import build_reduce_prompt

JSON_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(\{.*?\})\s*```", re.DOTALL)


def _clean_json_text(raw: str) -> str:
    # Strip trailing commas before closing } or ]
    cleaned = re.sub(r",(\s*[}\]])", r"\1", raw.strip())
    return cleaned


def extract_json_objects(markdown_text: str) -> list[dict[str, Any]]:
    """Robustly extract JSON objects from Gemini Markdown/plain replies."""
    objects: list[dict[str, Any]] = []

    for match in JSON_FENCE_RE.finditer(markdown_text):
        snippet = _clean_json_text(match.group(1))
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, dict):
                objects.append(parsed)
        except json.JSONDecodeError:
            continue

    if objects:
        return objects

    # Fallback: locate outermost { ... } block
    start = markdown_text.find("{")
    end = markdown_text.rfind("}")
    if start != -1 and end > start:
        snippet = _clean_json_text(markdown_text[start : end + 1])
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, dict):
                objects.append(parsed)
        except json.JSONDecodeError:
            pass

    return objects


def parse_map_output(
    text: str,
    default_batch_id: int = 1,
) -> tuple[list[str], list[str], list[ExemplarPair]]:
    """Parse one Map batch reply into (observations, anti_ai_contrasts, exemplars)."""
    objects = extract_json_objects(text)
    if not objects:
        raise ValueError(f"无法从第 {default_batch_id} 批回复中解析出合法 JSON，请确认回复包含 ```json 代码块。")

    observations: list[str] = []
    anti_ai: list[str] = []
    exemplars: list[ExemplarPair] = []

    for obj in objects:
        for item in obj.get("style_observations", []):
            s = str(item).strip()
            if s:
                observations.append(s)
        for item in obj.get("anti_ai_contrasts", []):
            s = str(item).strip()
            if s:
                anti_ai.append(s)
        for idx, raw_ex in enumerate(obj.get("exemplars", []), start=1):
            if not isinstance(raw_ex, dict):
                continue
            ex = ExemplarPair.from_dict(raw_ex)
            if not ex.id:
                ex.id = f"B{default_batch_id:02d}-{idx:02d}"
            if ex.scene_type not in SCENE_TYPES:
                ex.scene_type = "pacing_transition"
            # Require at least original_passage and plain_skeleton
            if len(ex.original_passage) >= 30 and len(ex.plain_skeleton) >= 15:
                exemplars.append(ex)

    return observations, anti_ai, exemplars


def import_map_outputs(
    map_dir: Path,
) -> tuple[list[str], list[str], list[ExemplarPair]]:
    """Load, validate, and deduplicate all Map output files in a directory."""
    if not map_dir.exists():
        raise FileNotFoundError(f"未找到 Map 输出目录: {map_dir}")

    files = sorted(
        p
        for p in map_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".md", ".json", ".txt"} and not p.name.startswith(".")
    )
    if not files:
        raise FileNotFoundError(f"目录 {map_dir} 中没有任何 Map 回复文件（支持 .md / .json / .txt）。")

    all_obs: list[str] = []
    all_anti: list[str] = []
    all_ex: list[ExemplarPair] = []
    seen_obs: set[str] = set()
    seen_anti: set[str] = set()
    seen_passages: set[str] = set()

    for idx, f in enumerate(files, start=1):
        obs, anti, exs = parse_map_output(f.read_text(encoding="utf-8"), default_batch_id=idx)
        for o in obs:
            if o not in seen_obs:
                seen_obs.add(o)
                all_obs.append(o)
        for a in anti:
            if a not in seen_anti:
                seen_anti.add(a)
                all_anti.append(a)
        for ex in exs:
            sig = re.sub(r"\s+", "", ex.original_passage)[:60]
            if sig and sig not in seen_passages:
                seen_passages.add(sig)
                all_ex.append(ex)

    for i, ex in enumerate(all_ex, start=1):
        ex.id = f"EX-{i:03d}"

    return all_obs, all_anti, all_ex


def build_reduce_bundle(
    workspace: Path,
    map_dir: Path | None = None,
    style_name: str | None = None,
) -> Path:
    """Aggregate all Map outputs with local stylometry report into a 1-click Reduce prompt file."""
    eff_map_dir = map_dir or (workspace / "relay" / "map_outputs")
    obs, anti, exemplars = import_map_outputs(eff_map_dir)

    stylometry_md_path = workspace / "analysis" / "stylometry_report.md"
    drift_path = workspace / "analysis" / "stylometry_report.json"
    entities_path = workspace / "analysis" / "entity_blocklist.json"
    manifest_path = workspace / "relay" / "pack_manifest.json"

    stylometry_md = stylometry_md_path.read_text(encoding="utf-8") if stylometry_md_path.exists() else ""
    drift = ArcDriftReport.from_dict(json.loads(drift_path.read_text(encoding="utf-8")))
    blocklist = (
        EntityBlocklist.from_dict(json.loads(entities_path.read_text(encoding="utf-8")))
        if entities_path.exists()
        else EntityBlocklist()
    )

    eff_style_name = style_name
    if not eff_style_name and manifest_path.exists():
        eff_style_name = json.loads(manifest_path.read_text(encoding="utf-8")).get("style_name")
    eff_style_name = eff_style_name or f"{drift.novel_title}文风"

    reduce_prompt = build_reduce_prompt(
        stylometry_md=stylometry_md,
        map_observations=obs,
        anti_ai_contrasts=anti,
        style_name=eff_style_name,
        blocked_preview=blocklist.all_blocked_terms(),
    )

    out_path = workspace / "relay" / "reduce_prompt_ready.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(reduce_prompt, encoding="utf-8")

    # Cache parsed map results for fast inspection
    (workspace / "relay" / "map_merged_cache.json").write_text(
        json.dumps(
            {
                "style_observations": obs,
                "anti_ai_contrasts": anti,
                "exemplar_count": len(exemplars),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return out_path


def _build_fallback_style_bible(
    style_name: str,
    stylometry_md: str,
    observations: list[str],
    anti_ai: list[str],
) -> str:
    obs_md = "\n".join(f"- {o}" for o in observations) or "- 保持简洁克制的叙事笔法。"
    anti_md = "\n".join(f"- {a}" for a in anti_ai) or "- 严禁使用大模型常见套话。"
    return f"""# 《{style_name}》文风圣经（本地汇总版）

> 注：未提供 Reduce 阶段网页回复，已自动基于本地 200 万字量化报告与 Map 提炼观察组装基础版文风圣经。

## 一、核心语言学与叙事观察
{obs_md}

## 二、反 AI 味对照清单
{anti_md}

---

{stylometry_md}
"""


def import_web_outputs(
    workspace: Path,
    map_dir: Path | None = None,
    reduce_file: Path | None = None,
    style_name: str | None = None,
    target_era: str = "mature",
) -> StyleAssetPack:
    """Import Gemini Web/AI Studio Map & Reduce outputs and build the standardized StyleAssetPack."""
    eff_map_dir = map_dir or (workspace / "relay" / "map_outputs")
    eff_reduce = reduce_file or (workspace / "relay" / "reduce_output.md")

    drift_path = workspace / "analysis" / "stylometry_report.json"
    stylometry_md_path = workspace / "analysis" / "stylometry_report.md"
    entities_path = workspace / "analysis" / "entity_blocklist.json"
    manifest_path = workspace / "relay" / "pack_manifest.json"

    if not drift_path.exists():
        raise FileNotFoundError(f"缺少量化分析报告：{drift_path}，请先运行 `styleforge analyze`。")

    drift = ArcDriftReport.from_dict(json.loads(drift_path.read_text(encoding="utf-8")))
    stylometry_md = stylometry_md_path.read_text(encoding="utf-8") if stylometry_md_path.exists() else ""
    blocklist = (
        EntityBlocklist.from_dict(json.loads(entities_path.read_text(encoding="utf-8")))
        if entities_path.exists()
        else EntityBlocklist()
    )

    eff_style_name = style_name
    if not eff_style_name and manifest_path.exists():
        eff_style_name = json.loads(manifest_path.read_text(encoding="utf-8")).get("style_name")
    eff_style_name = eff_style_name or f"{drift.novel_title}文风"

    obs, anti_ai, exemplars = import_map_outputs(eff_map_dir)

    if eff_reduce.exists():
        style_bible = eff_reduce.read_text(encoding="utf-8").strip()
    else:
        style_bible = _build_fallback_style_bible(eff_style_name, stylometry_md, obs, anti_ai)

    target_metrics = (
        drift.mature_metrics if target_era == "mature" else drift.overall_metrics
    )

    pack = StyleAssetPack(
        style_name=eff_style_name,
        source_novel_title=drift.novel_title,
        target_era=target_era,
        style_bible_markdown=style_bible,
        target_metrics=target_metrics,
        exemplars=exemplars,
        entity_blocklist=blocklist,
        map_observations=obs,
        anti_ai_rules=anti_ai,
    )

    save_asset_pack(workspace, pack)
    return pack


def save_asset_pack(workspace: Path, pack: StyleAssetPack) -> Path:
    """Persist StyleAssetPack to workspace/assets/."""
    assets_dir = workspace / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    pack_path = assets_dir / "style_asset_pack.json"
    pack_path.write_text(
        json.dumps(pack.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (assets_dir / "style_bible.md").write_text(
        pack.style_bible_markdown.strip() + "\n",
        encoding="utf-8",
    )
    return pack_path


def load_asset_pack(workspace: Path) -> StyleAssetPack:
    """Load persisted StyleAssetPack from workspace/assets/style_asset_pack.json."""
    pack_path = workspace / "assets" / "style_asset_pack.json"
    if not pack_path.exists():
        raise FileNotFoundError(
            f"未找到文风资产包：{pack_path}。请先运行 `styleforge import` 或 `styleforge run-api`。"
        )
    return StyleAssetPack.from_dict(json.loads(pack_path.read_text(encoding="utf-8")))
