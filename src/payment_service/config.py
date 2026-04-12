from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8')

    database_url: str
    rabbitmq_url: str
    api_key: str

    payment_gateway_success_rate: float = 0.9
    webhook_max_retries: int = 3


settings = Settings()
