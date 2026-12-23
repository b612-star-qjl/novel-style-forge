"""Prompt composer for single-pass and two-pass new-story writing with offline RAG."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from styleforge.importer import load_asset_pack
from styleforge.models import ExemplarPair, SCENE_TYPES
from styleforge.prompts import (
    build_single_pass_prompt,
    build_stage1_outline_to_draft_prompt,
    build_stage2_style_rewrite_prompt,
)
from styleforge.rag import ExemplarIndex, load_embeddings
from styleforge.sampler import infer_scene_type


def compose_writing_prompt(
    workspace: Path,
    mode: str = "two-pass",
    outline: str = "",
    draft: str = "",
    scene_type: str | None = None,
    target_words: int = 2000,
    top_k: int = 3,
    story_context: str = "",
    stage: str = "auto",
    query_embedding: list[float] | None = None,
) -> dict[str, Any]:
    """Assemble a ready-to-use Gemini Web or API writing prompt with RAG exemplars.

    - `mode="single-pass"`: builds a direct outline -> styled prose prompt.
    - `mode="two-pass"`:
        - If `stage="stage1"` (or `stage="auto"` without `draft`), builds Pass 1 (plot skeleton).
        - If `stage="stage2"` (or `stage="auto"` with `draft`), retrieves scene-matched reverse
          exemplars and builds Pass 2 (style rewrite).
    """
    if mode not in ("two-pass", "single-pass"):
        raise ValueError(f"不支持的写作模式 `{mode}`，可选：two-pass / single-pass")

    pack = load_asset_pack(workspace)
    embeddings = load_embeddings(workspace)
    index = ExemplarIndex(pack.exemplars, embeddings=embeddings)

    query_source = draft.strip() or outline.strip()
    if not query_source:
        raise ValueError("请至少提供新故事细纲（--outline）或平实草稿（--draft）。")

    if scene_type and scene_type not in SCENE_TYPES:
        raise ValueError(f"无效场景类型 `{scene_type}`，可选：{', '.join(SCENE_TYPES)}")
    resolved_scene = scene_type or infer_scene_type(query_source)

    retrieved_pairs: list[tuple[ExemplarPair, float]] = index.search(
        query_text=query_source,
        scene_type=resolved_scene,
        top_k=top_k,
        query_embedding=query_embedding,
    )
    exemplars = [ex for ex, _ in retrieved_pairs]

    resolved_stage = stage
    if mode == "single-pass":
        resolved_stage = "single-pass"
        prompt = build_single_pass_prompt(
            pack=pack,
            outline=outline or draft,
            exemplars=exemplars,
            scene_type=resolved_scene,
            target_words=target_words,
            story_context=story_context,
        )
    else:
        if stage == "stage1" or (stage == "auto" and not draft.strip()):
            resolved_stage = "stage1"
            prompt = build_stage1_outline_to_draft_prompt(
                outline=outline,
                scene_type=resolved_scene,
                target_words=target_words,
                story_context=story_context,
            )
        else:
            resolved_stage = "stage2"
            prompt = build_stage2_style_rewrite_prompt(
                pack=pack,
                plain_draft=draft or outline,
                exemplars=exemplars,
                scene_type=resolved_scene,
                target_words=target_words,
                story_context=story_context,
            )

    return {
        "mode": mode,
        "stage": resolved_stage,
        "scene_type": resolved_scene,
        "retrieved_exemplars": [
            {"id": ex.id, "scene_type": ex.scene_type, "score": score}
            for ex, score in retrieved_pairs
        ],
        "exemplar_objects": exemplars,
        "prompt": prompt,
        "pack": pack,
    }
