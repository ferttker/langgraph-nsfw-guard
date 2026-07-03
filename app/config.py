from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ark_api_key: str = ""
    ark_base_url: str = ""
    ark_vision_model: str = "qwen3.7-plus"

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    max_image_mb: int = 20
    http_timeout: int = 15

    db_url: str = "sqlite:///./nsfw.db"
    save_confidence_threshold: float = 0.85


settings = Settings()
