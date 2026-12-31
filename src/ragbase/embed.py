"""Vectors and reranking, behind two functions each: change the provider here and nowhere else.

embed_documents / embed_query: text → vector. rerank: question and texts → how well each text answers the question.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from functools import lru_cache
from typing import Any

import httpx

from ragbase.config import settings
from ragbase.words import terms

log = logging.getLogger(__name__)

VOYAGE = "https://api.voyageai.com/v1"
TEXT_MAX = 8000  # characters
WAIT = 6.0  # seconds, while a person is waiting: after that, search carries on without this step
REST = 60.0  # after a timeout, do not call that service again for this long
_resting: dict[str, float] = {}
_local = threading.Lock()  # one model run at a time: two at once on a laptop CPU are slower than one after the other


class ProviderError(RuntimeError):
    pass


def _post(path: str, body: dict[str, Any], timeout: float, tries: int) -> dict[str, Any]:
    key = settings().voyage_api_key
    if not key:
        raise ProviderError("VOYAGE_API_KEY is not set")
    error = ""
    for n in range(tries):
        if n:
            time.sleep(min(30, 2**n))
        try:
            r = httpx.post(VOYAGE + path, json=body, timeout=timeout, headers={"Authorization": f"Bearer {key}"})
        except httpx.HTTPError as e:
            error = type(e).__name__
            continue
        if r.status_code < 400:
            return r.json()
        error = f"{r.status_code} {r.text[:200]}"
        if r.status_code not in (408, 429) and r.status_code < 500:
            break
    raise ProviderError(f"Voyage {path}: {error}")


@lru_cache(maxsize=1)
def _embedder() -> Any:
    from fastembed import TextEmbedding

    return TextEmbedding(settings().embedding, cache_dir=str(settings().models_dir))


@lru_cache(maxsize=1)
def _reranker() -> Any:
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(settings().reranker, cache_dir=str(settings().models_dir))


def _hash(text: str) -> list[float]:
    """No meaning, only shared words. For tests: no download, no network, same result every time."""
    v = [0.0] * settings().embed_dim
    for t in terms(text):
        v[int.from_bytes(hashlib.sha256(t.encode()).digest()[:4], "big") % len(v)] += 1.0
    norm = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / norm for x in v]


def embed_documents(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    texts = [t[:TEXT_MAX] or " " for t in texts]
    s = settings()
    if s.embed_provider == "hash":
        return [_hash(t) for t in texts]
    if s.embed_provider == "local":
        with _local:
            return [v.tolist() for v in _embedder().passage_embed(texts, batch_size=8)]
    out: list[list[float]] = []
    for i in range(0, len(texts), 32):  # 32 passages of this size stay well under the token limit of one request
        body = {
            "model": s.embedding,
            "input": texts[i : i + 32],
            "input_type": "document",
            "output_dimension": s.embed_dim,
        }
        r = _post("/embeddings", body, timeout=120, tries=6)
        out += [d["embedding"] for d in sorted(r["data"], key=lambda d: d["index"])]
    return out


@lru_cache(maxsize=2000)
def _query(text: str) -> tuple[float, ...]:
    s = settings()
    if s.embed_provider == "hash":
        return tuple(_hash(text))
    if s.embed_provider == "local":
        with _local:
            return tuple(next(iter(_embedder().query_embed(text))).tolist())
    body = {"model": s.embedding, "input": [text], "input_type": "query", "output_dimension": s.embed_dim}
    return tuple(_quick("/embeddings", body)["data"][0]["embedding"])


def _quick(path: str, body: dict[str, Any]) -> dict[str, Any]:
    if time.monotonic() < _resting.get(path, 0.0):
        raise ProviderError(f"{path} was slow a moment ago, skipped")
    start = time.monotonic()
    try:
        return _post(path, body, timeout=WAIT, tries=1)
    except ProviderError:
        if time.monotonic() - start > WAIT / 2:
            _resting[path] = time.monotonic() + REST
        raise


def embed_query(text: str) -> tuple[float, ...] | None:
    """None when the service is down: search then runs on words alone, which beats an error page."""
    try:
        return _query(text[:TEXT_MAX])
    except ProviderError as e:
        log.warning("no query vector, searching by words only: %s", e)
        return None


def embed_passage(text: str) -> tuple[float, ...] | None:
    """A text compared as if it were a document, while a person waits. For HyDE."""
    s = settings()
    if s.embed_provider != "voyage":
        return tuple(embed_documents([text])[0])
    body = {"model": s.embedding, "input": [text], "input_type": "document", "output_dimension": s.embed_dim}
    try:
        return tuple(_quick("/embeddings", body)["data"][0]["embedding"])
    except ProviderError as e:
        log.warning("no vector for the imagined passage: %s", e)
        return None


def rerank(query: str, texts: list[str]) -> list[float] | None:
    """One score per text, in the order given. None: no reranker, or it is down; the caller keeps its own order."""
    s = settings()
    if not texts or s.rerank_provider == "none":
        return None
    texts = [t[:4000] for t in texts]
    if s.rerank_provider == "local":
        with _local:
            return [float(x) for x in _reranker().rerank(query, texts, batch_size=8)]
    try:
        r = _quick("/rerank", {"model": s.reranker, "query": query, "documents": texts})
    except ProviderError as e:
        log.warning("no reranking: %s", e)
        return None
    out = [0.0] * len(texts)
    for x in r["data"]:
        out[x["index"]] = float(x["relevance_score"])
    return out
