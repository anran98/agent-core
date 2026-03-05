from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str = ""

    # Postgres
    database_url: str = "postgresql://postgres:postgres@localhost:5432/agent_core"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Langfuse
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Embeddings
    embedding_provider: str = "voyage"  # voyage | openai | fake
    embedding_api_key: str = ""
    embedding_model: str = "voyage-3-lite"

    # Agent defaults
    default_model: str = "claude-sonnet-4-6"
    max_tool_calls_per_run: int = 50
    max_tokens: int = 4096

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
