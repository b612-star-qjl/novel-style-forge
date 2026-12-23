"""Optional google-genai API adapter for automated Map-Reduce, caching, writing, and revision."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol

from styleforge.composer import compose_writing_prompt
from styleforge.evaluator import evaluate_text
from styleforge.exporter import export_gems_bundle
from styleforge.importer import build_reduce_bundle, import_web_outputs, load_asset_pack
from styleforge.models import StyleAssetPack
from styleforge.packager import pack_web_relay
from styleforge.prompts import (
    build_gem_instructions,
    build_llm_judge_prompt,
    build_revision_prompt,
)
from styleforge.rag import ExemplarIndex, load_embeddings, save_embeddings


class GeminiBackend(Protocol):
    """Minimal protocol implemented by GoogleGenAIBackend and test mocks."""

    def generate(
        self,
        prompt: str,
        model: str,
        system_instruction: str | None = None,
        cached_content: str | None = None,
        temperature: float = 0.7,
    ) -> str: ...

    def embed(
        self,
        texts: list[str],
        model: str = "gemini-embedding-001",
    ) -> list[list[float]]: ...

    def create_cache(
        self,
        content: str,
        model: str,
        system_instruction: str | None = None,
        ttl_seconds: int = 3600,
    ) -> str: ...


class GoogleGenAIBackend:
    """Lazy-imported adapter around the official `google-genai` Python SDK."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError(
                "未检测到 GEMINI_API_KEY 环境变量。若你不想使用付费 API，请直接使用零 API 的网页接力命令："
                "`styleforge pack` → 上传至 Gemini 网页版/AI Studio → `styleforge import`。"
            )
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "未安装可选依赖 `google-genai`。请运行 `pip install 'novel-style-forge[api]'`，"
                "或直接使用无需 API 的零依赖网页接力模式。"
            ) from exc

        self._genai = genai
        self._types = types
        self._client = genai.Client(api_key=key)

    def generate(
        self,
        prompt: str,
        model: str,
        system_instruction: str | None = None,
        cached_content: str | None = None,
        temperature: float = 0.7,
    ) -> str:
        config_kwargs: dict[str, Any] = {"temperature": temperature}
        if system_instruction and not cached_content:
            config_kwargs["system_instruction"] = system_instruction
        if cached_content:
            config_kwargs["cached_content"] = cached_content
        config = self._types.GenerateContentConfig(**config_kwargs)
        resp = self._client.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
        return (resp.text or "").strip()

    def embed(
        self,
        texts: list[str],
        model: str = "gemini-embedding-001",
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            resp = self._client.models.embed_content(model=model, contents=text)
            if hasattr(resp, "embeddings") and resp.embeddings:
                vectors.append(list(resp.embeddings[0].values))
            elif hasattr(resp, "embedding") and resp.embedding:
                vectors.append(list(resp.embedding.values))
            else:
                vectors.append([])
        return vectors

    def create_cache(
        self,
        content: str,
        model: str,
        system_instruction: str | None = None,
        ttl_seconds: int = 3600,
    ) -> str:
        cfg_kwargs: dict[str, Any] = {
            "contents": [content],
            "ttl": f"{ttl_seconds}s",
        }
        if system_instruction:
            cfg_kwargs["system_instruction"] = system_instruction
        cache = self._client.caches.create(
            model=model,
            config=self._types.CreateCachedContentConfig(**cfg_kwargs),
        )
        return str(cache.name)


def run_api_extraction(
    workspace: Path,
    backend: GeminiBackend,
    target: str = "aistudio",
    era: str = "mature",
    chapter_range: tuple[int, int] | None = None,
    style_name: str | None = None,
    map_model: str = "gemini-2.5-flash",
    reduce_model: str = "gemini-2.5-pro",
    embedding_model: str = "gemini-embedding-001",
    build_embeddings: bool = True,
) -> StyleAssetPack:
    """Automate the full Map-Reduce extraction, embedding build, and Gems export via Gemini API."""
    manifest = pack_web_relay(
        workspace=workspace,
        target=target,
        era=era,
        chapter_range=chapter_range,
        style_name=style_name,
    )

    map_outputs_dir = workspace / "relay" / "map_outputs"
    map_outputs_dir.mkdir(parents=True, exist_ok=True)
    for old in map_outputs_dir.glob("map_output_*.md"):
        old.unlink()

    for idx, batch_path_str in enumerate(manifest["batch_files"], start=1):
        prompt = Path(batch_path_str).read_text(encoding="utf-8")
        reply = backend.generate(prompt=prompt, model=map_model, temperature=0.3)
        (map_outputs_dir / f"map_output_{idx:02d}.md").write_text(reply, encoding="utf-8")

    reduce_prompt_path = build_reduce_bundle(
        workspace=workspace,
        map_dir=map_outputs_dir,
        style_name=manifest["style_name"],
    )
    reduce_reply = backend.generate(
        prompt=reduce_prompt_path.read_text(encoding="utf-8"),
        model=reduce_model,
        temperature=0.4,
    )
    reduce_out_path = workspace / "relay" / "reduce_output.md"
    reduce_out_path.write_text(reduce_reply, encoding="utf-8")

    pack = import_web_outputs(
        workspace=workspace,
        map_dir=map_outputs_dir,
        reduce_file=reduce_out_path,
        style_name=manifest["style_name"],
        target_era="mature" if era == "mature" else "overall",
    )

    if build_embeddings and pack.exemplars:
        texts = [
            f"{ex.scene_type} {ex.plain_skeleton} {ex.craft_notes} {' '.join(ex.tags)}"
            for ex in pack.exemplars
        ]
        vecs = backend.embed(texts=texts, model=embedding_model)
        emb_map = {ex.id: vec for ex, vec in zip(pack.exemplars, vecs) if vec}
        if emb_map:
            save_embeddings(workspace, emb_map)

    export_gems_bundle(workspace)
    return pack


def generate_with_api(
    workspace: Path,
    backend: GeminiBackend,
    mode: str = "two-pass",
    outline: str = "",
    draft: str = "",
    scene_type: str | None = None,
    target_words: int = 2000,
    top_k: int = 3,
    story_context: str = "",
    model: str = "gemini-2.5-pro",
    draft_model: str = "gemini-2.5-flash",
    embedding_model: str = "gemini-embedding-001",
    use_cache: bool = False,
    auto_revise: bool = True,
    threshold: float = 80.0,
    run_llm_judge: bool = False,
) -> dict[str, Any]:
    """Generate a new-story chapter via Gemini API with optional caching and 1-round auto-revision."""
    pack = load_asset_pack(workspace)
    cached_name: str | None = None

    if use_cache:
        cache_body = pack.style_bible_markdown + "\n\n" + "\n\n".join(
            f"[{ex.id}] {ex.plain_skeleton}\n=>\n{ex.original_passage}"
            for ex in pack.exemplars
        )
        cached_name = backend.create_cache(
            content=cache_body,
            model=model,
            system_instruction=build_gem_instructions(pack),
        )

    # Optional query embedding if embeddings were prebuilt
    query_vec: list[float] | None = None
    existing_embs = load_embeddings(workspace)
    query_text = draft.strip() or outline.strip()
    if existing_embs and query_text:
        vecs = backend.embed([query_text], model=embedding_model)
        if vecs and vecs[0]:
            query_vec = vecs[0]

    stage1_draft = draft.strip()
    if mode == "two-pass" and not stage1_draft:
        s1 = compose_writing_prompt(
            workspace=workspace,
            mode="two-pass",
            outline=outline,
            scene_type=scene_type,
            target_words=target_words,
            top_k=top_k,
            story_context=story_context,
            stage="stage1",
            query_embedding=query_vec,
        )
        stage1_draft = backend.generate(
            prompt=s1["prompt"],
            model=draft_model,
            temperature=0.6,
        )

    composed = compose_writing_prompt(
        workspace=workspace,
        mode=mode,
        outline=outline,
        draft=stage1_draft if mode == "two-pass" else "",
        scene_type=scene_type,
        target_words=target_words,
        top_k=top_k,
        story_context=story_context,
        stage="stage2" if mode == "two-pass" else "single-pass",
        query_embedding=query_vec,
    )

    sys_inst = build_gem_instructions(pack)
    initial_text = backend.generate(
        prompt=composed["prompt"],
        model=model,
        system_instruction=sys_inst,
        cached_content=cached_name,
        temperature=0.75,
    )

    initial_report = evaluate_text(initial_text, pack=pack, threshold=threshold)
    final_text = initial_text
    final_report = initial_report
    revised = False

    if auto_revise and not initial_report.passed:
        rev_prompt = build_revision_prompt(initial_text, initial_report, pack)
        final_text = backend.generate(
            prompt=rev_prompt,
            model=model,
            system_instruction=sys_inst,
            cached_content=cached_name,
            temperature=0.5,
        )
        final_report = evaluate_text(final_text, pack=pack, threshold=threshold)
        revised = True

    if run_llm_judge:
        judge_prompt = build_llm_judge_prompt(
            generated_text=final_text,
            reference_exemplars=composed["exemplar_objects"],
            pack=pack,
        )
        final_report.llm_judge_notes = backend.generate(
            prompt=judge_prompt,
            model=model,
            temperature=0.2,
        )

    return {
        "mode": mode,
        "scene_type": composed["scene_type"],
        "retrieved_exemplars": composed["retrieved_exemplars"],
        "stage1_draft": stage1_draft,
        "initial_text": initial_text,
        "initial_score": initial_report.overall_score,
        "final_text": final_text,
        "final_report": final_report,
        "revised": revised,
        "cached_content": cached_name,
    }


def run_llm_judge_on_text(
    workspace: Path,
    text: str,
    backend: GeminiBackend,
    model: str = "gemini-2.5-pro",
) -> str:
    """Run optional LLM-as-a-Judge blind evaluation on an existing generated chapter."""
    pack = load_asset_pack(workspace)
    index = ExemplarIndex(pack.exemplars, embeddings=load_embeddings(workspace))
    refs = [ex for ex, _ in index.search(text, top_k=3)]
    prompt = build_llm_judge_prompt(text, refs, pack)
    return backend.generate(prompt=prompt, model=model, temperature=0.2)
