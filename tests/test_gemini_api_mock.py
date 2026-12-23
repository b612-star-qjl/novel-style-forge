"""Tests for the optional Gemini API adapter using a deterministic mock backend."""

from __future__ import annotations

from pathlib import Path

from styleforge.cli import run_analyze
from styleforge.gemini_api import generate_with_api, run_api_extraction, run_llm_judge_on_text
from tests.fixtures import (
    SIMULATED_MAP_REPLY_1,
    SIMULATED_MAP_REPLY_2,
    SIMULATED_REDUCE_BIBLE,
    build_synthetic_novel_text,
)


class MockGeminiBackend:
    """Deterministic in-memory mock implementing GeminiBackend protocol."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self._map_idx = 0
        self._gen_count = 0

    def generate(
        self,
        prompt: str,
        model: str,
        system_instruction: str | None = None,
        cached_content: str | None = None,
        temperature: float = 0.7,
    ) -> str:
        self.calls.append(
            {
                "model": model,
                "cached_content": cached_content,
                "has_sys": bool(system_instruction),
                "prompt_head": prompt[:60],
            }
        )
        if "文风微观解剖" in prompt:
            self._map_idx += 1
            return SIMULATED_MAP_REPLY_1 if self._map_idx % 2 == 1 else SIMULATED_MAP_REPLY_2
        if "合成六维" in prompt:
            return SIMULATED_REDUCE_BIBLE
        if "阶段一：纯剧情骨架" in prompt:
            return "陈默带着缺口账本找到周岚。周岚质问他为何越权查账。陈默冷淡回应并给出最后期限。"
        if "精准修稿任务" in prompt:
            # Clean revised text passing all gates
            return (
                "灯芯跳了一下。陈默把账本推过桌面。\n"
                "“三千吨煤，账对不上。”他抬眼。\n"
                "“谁让你碰调度账？”周岚按住桌沿。\n"
                "“数字自己跳出来的。”陈默起身，“明早八点前，给我解释。”\n"
                "屋里静了一瞬。风刮过铁窗。他推门离开，没再回头。\n"
            )
        if "文体鉴定专家" in prompt:
            return "总分：91/100。短句断拍与对话冷感高度贴合原著成熟期。"

        # Initial Pass 2 generation: intentionally includes a leaked source entity + AI cliché to trigger auto-revise!
        self._gen_count += 1
        return (
            "陈默眼神中闪过一丝不易察觉的寒芒，空气仿佛凝固了。\n"
            "他深吸了一口气，想起青霜宗的旧账，嘴角勾起一抹冷笑，心中掀起惊涛骇浪。\n"
        )

    def embed(self, texts: list[str], model: str = "gemini-embedding-001") -> list[list[float]]:
        # Simple deterministic 4-d vector based on text length/keywords
        vecs: list[list[float]] = []
        for t in texts:
            vecs.append(
                [
                    1.0 if "对话" in t or "谈判" in t else 0.2,
                    1.0 if "动作" in t or "刺客" in t else 0.2,
                    1.0 if "心理" in t or "疑点" in t else 0.2,
                    1.0 if "夜色" in t or "环境" in t else 0.2,
                ]
            )
        return vecs

    def create_cache(
        self,
        content: str,
        model: str,
        system_instruction: str | None = None,
        ttl_seconds: int = 3600,
    ) -> str:
        return f"cachedContents/mock-{model}-123"


def test_api_extraction_and_two_pass_auto_revise_with_cache(tmp_path: Path) -> None:
    novel_path = tmp_path / "novel.txt"
    novel_path.write_text(build_synthetic_novel_text(), encoding="utf-8")
    ws = tmp_path / "ws_api"
    run_analyze(novel_path, ws)

    backend = MockGeminiBackend()
    pack = run_api_extraction(
        workspace=ws,
        backend=backend,
        target="web",
        style_name="API自动化测试文风",
        build_embeddings=True,
    )
    assert len(pack.exemplars) >= 2
    assert (ws / "assets" / "embeddings.json").exists()
    assert (ws / "gems_bundle" / "00_GEM_INSTRUCTIONS.md").exists()

    result = generate_with_api(
        workspace=ws,
        backend=backend,
        mode="two-pass",
        outline="陈默拿能源暗账与周岚深夜对质。",
        scene_type="dialogue_conflict",
        use_cache=True,
        auto_revise=True,
        threshold=75.0,
        run_llm_judge=True,
    )

    assert result["cached_content"] == "cachedContents/mock-gemini-2.5-pro-123"
    assert result["revised"] is True
    assert result["final_report"].overall_score > result["initial_score"]
    assert result["final_report"].entity_leaks == []
    assert "91/100" in result["final_report"].llm_judge_notes

    judge_note = run_llm_judge_on_text(ws, result["final_text"], backend)
    assert "91/100" in judge_note
