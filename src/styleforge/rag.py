"""Offline scene-aware BM25 + Chinese N-gram retriever with optional embedding fusion."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from styleforge.models import ExemplarPair
from styleforge.sampler import infer_scene_type

CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]+")


def tokenize_zh_ngrams(text: str) -> list[str]:
    """Zero-dependency tokenizer producing Chinese bigrams, trigrams, and alphanumeric tokens."""
    tokens: list[str] = []
    for seg in CJK_SEQ_RE.findall(text):
        if seg.isascii():
            tokens.append(seg.lower())
            continue
        n = len(seg)
        if n == 1:
            tokens.append(seg)
        else:
            for i in range(n - 1):
                tokens.append(seg[i : i + 2])
            for i in range(n - 2):
                tokens.append(seg[i : i + 3])
    return tokens


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class ExemplarIndex:
    """Portable scene-aware BM25 + optional embedding hybrid index over ExemplarPairs."""

    def __init__(
        self,
        exemplars: list[ExemplarPair],
        embeddings: dict[str, list[float]] | None = None,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.exemplars = list(exemplars)
        self.embeddings = dict(embeddings or {})
        self.k1 = k1
        self.b = b

        self._doc_tokens: list[Counter[str]] = []
        self._doc_lens: list[int] = []
        self._df: Counter[str] = Counter()

        for ex in self.exemplars:
            # Index plain_skeleton + craft_notes + tags (deliberately avoiding source IP names)
            searchable = " ".join(
                [
                    ex.scene_type,
                    ex.tension,
                    ex.plain_skeleton,
                    ex.craft_notes,
                    " ".join(ex.tags),
                ]
            )
            toks = tokenize_zh_ngrams(searchable)
            tf = Counter(toks)
            self._doc_tokens.append(tf)
            self._doc_lens.append(len(toks))
            for tok in tf:
                self._df[tok] += 1

        self._avgdl = (
            sum(self._doc_lens) / len(self._doc_lens) if self._doc_lens else 1.0
        )

    def _bm25_score(self, query_tokens: list[str], doc_idx: int) -> float:
        n_docs = len(self.exemplars)
        if n_docs == 0:
            return 0.0
        tf_map = self._doc_tokens[doc_idx]
        dl = self._doc_lens[doc_idx] or 1
        score = 0.0
        for q in set(query_tokens):
            tf = tf_map.get(q, 0)
            if tf == 0:
                continue
            df = self._df.get(q, 0)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / max(1.0, self._avgdl)))
            score += idf * (tf * (self.k1 + 1.0) / denom)
        return score

    def search(
        self,
        query_text: str,
        scene_type: str | None = None,
        top_k: int = 3,
        query_embedding: list[float] | None = None,
    ) -> list[tuple[ExemplarPair, float]]:
        """Return top-K exemplars matching scene type and structural/semantic context."""
        if not self.exemplars:
            return []

        target_scene = scene_type or infer_scene_type(query_text)
        q_tokens = tokenize_zh_ngrams(f"{target_scene} {query_text}")

        scored: list[tuple[ExemplarPair, float]] = []
        bm25_raw = [self._bm25_score(q_tokens, i) for i in range(len(self.exemplars))]
        max_bm25 = max(bm25_raw) if bm25_raw else 1.0
        if max_bm25 <= 0.0:
            max_bm25 = 1.0

        for idx, ex in enumerate(self.exemplars):
            norm_bm25 = bm25_raw[idx] / max_bm25
            scene_bonus = 1.2 if ex.scene_type == target_scene else 0.0

            embed_bonus = 0.0
            if query_embedding is not None and ex.id in self.embeddings:
                cos = _cosine_similarity(query_embedding, self.embeddings[ex.id])
                embed_bonus = max(0.0, cos) * 1.5

            total = round(scene_bonus + norm_bm25 + embed_bonus, 4)
            scored.append((ex, total))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[: max(1, top_k)]


def save_embeddings(workspace: Path, embeddings: dict[str, list[float]]) -> Path:
    path = workspace / "assets" / "embeddings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(embeddings, ensure_ascii=False), encoding="utf-8")
    return path


def load_embeddings(workspace: Path) -> dict[str, list[float]]:
    path = workspace / "assets" / "embeddings.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): [float(x) for x in v] for k, v in data.items()}
    except (ValueError, TypeError):
        return {}
