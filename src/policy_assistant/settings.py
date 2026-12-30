"""Settings, read from environment variables or the .env file."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    database_url: str = "postgresql://policy:policy@localhost:5432/policy"
    # SecretStr hides the key if settings are ever printed or logged.
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    # Kept below the free limit. Check yours at https://aistudio.google.com/rate-limit
    gemini_requests_per_minute: int = Field(default=10, gt=0)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    documents_file: Path = PROJECT_ROOT / "data" / "documents.yaml"
    pdf_dir: Path = PROJECT_ROOT / "data" / "pdfs"
    certs_dir: Path = PROJECT_ROOT / "data" / "certs"
    model_cache_dir: Path = PROJECT_ROOT / ".cache" / "models"
    embeddings_dir: Path = PROJECT_ROOT / ".cache" / "embeddings"
    recordings_dir: Path = PROJECT_ROOT / "evals" / "recordings"
