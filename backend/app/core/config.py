from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ENV_PATH), ".env"),
        extra="ignore"
    )

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    reset_token_minutes: int = 15
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-120b"
    llm_api_key: str = ""
    gemini_api_key: str = ""       # embeddings for the RAG (gemini-embedding-001)
    cors_origins: str = "http://localhost:5173"
    smtp_host: str = ""            # empty = print the code in the console (dev)
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    brevo_api_key: str = ""        # if set, emails go through Brevo's HTTPS API (works on Render free)
    verify_code_minutes: int = 10
    frontend_url: str = "http://localhost:5173"   # used to build the reset link

settings = Settings()