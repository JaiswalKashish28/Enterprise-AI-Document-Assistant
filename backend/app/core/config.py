from pathlib import Path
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


settings = Settings()
