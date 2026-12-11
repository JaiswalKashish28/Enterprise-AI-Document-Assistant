from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    azure_embedding_endpoint: str
    azure_embedding_api_key: str
    azure_embedding_deployment: str
    azure_embedding_api_version: str
    embedding_dimensions: int
    anthropic_foundry_base_url: str
    anthropic_foundry_api_key: str
    anthropic_model: str
    revin_insights_azure_openai_endpoint: str
    revin_insights_azure_openai_apikey: str
    revin_insights_azure_api_version: str
    revin_insights_azure_api_model: str
    database_url: str = "sqlite:///./app.db"
    jwt_secret_key: str = "change-this-secret-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    brevo_sender_name: str = "DocuMind"
    brevo_request_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    frontend_url: str = "http://localhost:5173"
    document_max_upload_size_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    document_storage_dir: Path = BACKEND_DIR / "storage" / "documents"


settings = Settings()
