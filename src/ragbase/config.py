"""All settings in one place. Read from the environment, then from .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = "postgresql://ragbase:ragbase@127.0.0.1:5544/ragbase"

    source: Literal["folder", "google_drive"] = "folder"
    source_folder: Path = Path("samples/docs")
    source_url: str = ""  # address where readers can open that folder; empty: links are file:// paths on this machine
    permissions_file: Path = Path("samples/permissions.csv")
    members_file: Path = Path("samples/members.csv")
    google_drive_id: str = ""
    google_service_account_file: Path = Path("service-account.json")
    google_service_account_json: str = ""  # the content of that file, for hosts where you can only set variables

    # local: both default models are multilingual and Apache-2.0, about 1.7 GB on disk together
    embed_provider: Literal["local", "voyage", "hash"] = "local"
    embed_model: str = ""  # empty: the provider's default below
    embed_dim: int = 1024
    rerank_provider: Literal["local", "voyage", "none"] = "local"
    rerank_model: str = ""
    voyage_api_key: str = ""
    models_dir: Path = Path.home() / ".cache" / "ragbase"

    anthropic_api_key: str = ""  # empty: the environment, or the sign-in of `ant auth login`
    answer_model: str = "claude-opus-5-6"
    answer_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    small_model: str = "claude-haiku-5-5"  # summaries, and the optional steps below
    cards: Literal["auto", "off"] = "auto"

    # Optional techniques, see docs/10-techniques.md. Each costs model calls; measure before you keep one
    query_help: Literal["off", "hyde", "multi"] = "off"  # HyDE, or several wordings of the question
    check_search: Literal["on", "off"] = "off"  # corrective RAG: judge what was found, search again if it is not enough
    graph: Literal["on", "off"] = "off"  # graph RAG: note entities and relations while loading
    vision: Literal["on", "off"] = "off"  # multimodal: read images and scanned pages while loading
    vision_model: str = "claude-sonnet-5-6"

    auth_mode: Literal["local", "token"] = "local"
    local_user: str = "admin@example.com"
    public_url: str = "http://localhost:8000"

    # Loader brakes, see docs/02-loading.md
    max_new_files: int = 2000  # more new files than this in one pass: hold them until someone says --force
    max_removed_share: float = 0.1  # more of the store than this gone in one pass: hold, the listing is probably broken
    sync_every_seconds: int = 300
    load_workers: int = 4

    @property
    def embedding(self) -> str:
        default = {"local": "Qwen/Qwen3-Embedding-0.6B-Q", "voyage": "voyage-4-large", "hash": "hash"}
        return self.embed_model or default[self.embed_provider]

    @property
    def reranker(self) -> str:
        default = {"local": "BAAI/bge-reranker-v2-m3-int8", "voyage": "rerank-3", "none": ""}
        return self.rerank_model or default[self.rerank_provider]


@lru_cache
def settings() -> Settings:
    return Settings()
