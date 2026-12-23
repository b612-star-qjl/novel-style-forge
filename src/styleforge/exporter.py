"""Export standardized StyleAssetPack into a ready-to-upload Gemini Gems / AI Studio bundle."""

from __future__ import annotations

from pathlib import Path

from styleforge.importer import load_asset_pack
from styleforge.models import ExemplarPair, SCENE_LABELS_ZH, StyleAssetPack
from styleforge.prompts import build_gem_instructions


def _format_exemplar_group_md(
    title: str,
    subtitle: str,
    exemplars: list[ExemplarPair],
) -> str:
    lines = [
        f"# {title}",
        "",
        f"> {subtitle}",
        "> **重要声明**：下列原著段落仅用于学习句法节奏、动词质地、感官调度与留白手法，**严禁将其中任何原著人名、地名、门派或设定带入新故事**。",
        "",
    ]
    if not exemplars:
        lines.append("（该分组暂无导入的对照范文，可在 Map 阶段补充更多对应场景切片。）")
        return "\n".join(lines) + "\n"

    for ex in exemplars:
        scene_zh = SCENE_LABELS_ZH.get(ex.scene_type, ex.scene_type)
        tag_str = " / ".join(ex.tags) if ex.tags else "常规"
        lines.extend(
            [
                f"## {ex.id} | 场景：{scene_zh} | 张力：{ex.tension} | 标签：{tag_str}",
                "",
                "### 1. 白开水骨架（输入基线）",
                ex.plain_skeleton,
                "",
                "### 2. 原著成品（目标文风参考，严禁复用原著实体）",
                "```text",
                ex.original_passage,
                "```",
                "",
                "### 3. 改写增量拆解（如何从 1 变成 2）",
                ex.craft_notes,
                "",
                "---",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _format_guard_file_md(pack: StyleAssetPack) -> str:
    chars = [f"{w}({c})" for w, c in pack.entity_blocklist.character_names[:80]]
    world = [f"{w}({c})" for w, c in pack.entity_blocklist.world_terms[:100]]
    custom = pack.entity_blocklist.custom_blocked

    lines = [
        f"# 「{pack.style_name}」防串戏实体黑名单与去 AI 味红线",
        "",
        "## 一、原著高频专名黑名单（创作全新故事时严禁出现）",
        "",
        "### 1. 原著人名与称谓",
        "、".join(chars) if chars else "（无）",
        "",
        "### 2. 原著地名 / 势力 / 体系 / 器物专词",
        "、".join(world) if world else "（无）",
        "",
    ]
    if custom:
        lines.extend(["### 3. 人工追加禁词", "、".join(custom), ""])

    lines.extend(
        [
            "## 二、去 AI 味红线（中文大模型常见套话禁忌）",
            "",
            "以下高频套话在未获原著明确背书时严禁使用，请改用具体物理动作、白描物象或简短停顿替代：",
            "- 严禁：`眼神/眸中闪过一丝不易察觉的……`",
            "- 严禁：`空气仿佛在这一刻凝固 / 时间仿佛静止`",
            "- 严禁：`嘴角微微勾起一抹冷笑/弧度`",
            "- 严禁：`深吸了一口气` 作为情绪过渡万能胶",
            "- 严禁：`心中掀起惊涛骇浪 / 五味杂陈 / 百感交集`",
            "- 严禁：高频堆砌 `不禁 / 不由得 / 仿佛 / 宛如` 与议论文收尾词（`总而言之 / 归根结底`）",
            "",
        ]
    )
    if pack.anti_ai_rules:
        lines.append("### 原著专属反 AI 味替代技法")
        for rule in pack.anti_ai_rules:
            lines.append(f"- {rule}")
        lines.append("")

    if pack.target_metrics.ai_cliche_baseline_per_10k:
        lines.extend(
            [
                "### 原著自身基线参考（每万字出现次数）",
                "",
                "| 套话类别 | 原著基线（次/万字） |",
                "| :--- | ---: |",
            ]
        )
        for name, val in pack.target_metrics.ai_cliche_baseline_per_10k.items():
            lines.append(f"| {name} | {val:.2f} |")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _format_upload_guide(pack: StyleAssetPack, out_dir: Path) -> str:
    return f"""# Gemini Gems / AI Studio 挂载指南（「{pack.style_name}」）

本目录包含 5 个核心资产文件（符合 Gemini Gems 知识库上限规范），零代码即可在 Gemini 网页版或 AI Studio 中长期调用。

## 方式 A：创建专属 Gemini Gem（推荐，一次配置永久复用）
1. 打开 [Gemini](https://gemini.google.com) → 左侧栏进入 **Gem 管理器（Gem Manager）** → 点击 **新建 Gem**。
2. **名称**：`{pack.style_name}执笔引擎`
3. **指令（Instructions）**：打开 `00_GEM_INSTRUCTIONS.md`，全文复制粘贴进去。
4. **知识（Knowledge）**：点击上传文件，一次性上传以下 **4 个文件**：
   - `01_style_bible.md`
   - `02_few_shot_dialogue_action.md`
   - `03_few_shot_psychology_atmosphere.md`
   - `04_anti_bleed_and_anti_ai_guard.md`
5. 保存后即可直接向这个 Gem 发新故事细纲或平淡草稿开始创作！

## 方式 B：在 Google AI Studio 中调用
1. 打开 [Google AI Studio](https://aistudio.google.com) → 选择 `Gemini 2.5 Pro`（创作正文质感最佳）。
2. 将 `00_GEM_INSTRUCTIONS.md` 粘贴进顶部的 **System Instructions**。
3. 将 `01` ~ `04` 四个文件作为首轮参考附件上传，或搭配本地 `styleforge compose` 动态按场景注入 Top-K 范文。

## 写完一章后的质检闭环
把 Gemini 生成的章节保存为 `draft.txt`，运行：
```bash
styleforge evaluate "{out_dir.parent}" --text draft.txt
```
即可获得 0~100 量化文风还原分、原著串戏扫描、AI 味检测以及可直接复制回 Gem 的精准修稿 Prompt！
"""


def export_gems_bundle(
    workspace: Path,
    output_dir: Path | None = None,
) -> dict[str, Path]:
    """Export StyleAssetPack into a 5-file Gemini Gems / AI Studio knowledge pack."""
    pack = load_asset_pack(workspace)
    out_dir = output_dir or (workspace / "gems_bundle")
    out_dir.mkdir(parents=True, exist_ok=True)

    f0 = out_dir / "00_GEM_INSTRUCTIONS.md"
    f1 = out_dir / "01_style_bible.md"
    f2 = out_dir / "02_few_shot_dialogue_action.md"
    f3 = out_dir / "03_few_shot_psychology_atmosphere.md"
    f4 = out_dir / "04_anti_bleed_and_anti_ai_guard.md"
    guide = out_dir / "README_HOW_TO_UPLOAD.md"

    f0.write_text(build_gem_instructions(pack).strip() + "\n", encoding="utf-8")
    f1.write_text(pack.style_bible_markdown.strip() + "\n", encoding="utf-8")

    group_da = [
        e for e in pack.exemplars if e.scene_type in ("dialogue_conflict", "action_combat")
    ]
    group_pa = [
        e
        for e in pack.exemplars
        if e.scene_type in ("psychology", "atmosphere", "pacing_transition")
    ]

    f2.write_text(
        _format_exemplar_group_md(
            title=f"「{pack.style_name}」逆向对照范文库（对话冲突 & 动作紧张）",
            subtitle="适用于言语交锋、审讯谈判、打斗追逐与高压紧张场面。",
            exemplars=group_da,
        ),
        encoding="utf-8",
    )
    f3.write_text(
        _format_exemplar_group_md(
            title=f"「{pack.style_name}」逆向对照范文库（心理博弈 & 环境烘托 & 推进过渡）",
            subtitle="适用于内心独白、权衡博弈、景物渲染、日常过场与章节收束钩子。",
            exemplars=group_pa,
        ),
        encoding="utf-8",
    )
    f4.write_text(_format_guard_file_md(pack), encoding="utf-8")
    guide.write_text(_format_upload_guide(pack, out_dir), encoding="utf-8")

    return {
        "instructions": f0,
        "style_bible": f1,
        "few_shot_dialogue_action": f2,
        "few_shot_psychology_atmosphere": f3,
        "anti_bleed_guard": f4,
        "upload_guide": guide,
    }
