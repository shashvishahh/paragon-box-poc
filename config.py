from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    paragon_project_id: str
    paragon_signing_key: str  # Full RSA PEM private key
    paragon_token_ttl: int = 3600  # seconds

    # Paragon service base URLs
    paragon_proxy_base: str = "https://proxy.useparagon.com"
    paragon_actionkit_base: str = "https://actionkit.useparagon.com"


settings = Settings()
