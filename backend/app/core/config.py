from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "FinSentry AI"
    API_VERSION: str = "v1"

    DATABASE_URL: str = "sqlite:///./finsentry.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()