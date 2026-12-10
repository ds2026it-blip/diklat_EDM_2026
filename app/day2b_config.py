from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Day-2B API settings, read from environment variables or .env.

    The LLM, embedding and Qdrant settings are read by the Day-2 modules
    (llm_utils.py, rag_engine_day2.py); only API-level settings live here.
    """
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 0.0.0.0 makes the API reachable from other machines (needed for Docker clients such as
    # Flowise via host.docker.internal). The API has NO authentication and the caller chooses
    # the role, so on a shared network use 127.0.0.1 instead.
    api_host: str = "0.0.0.0"
    api_port: int = 8088

    audit_log_path: str = "data/reports/day2b/audit_log.jsonl"
    # Questions can contain personal data. Set AUDIT_LOG_QUESTION=false to log only a hash.
    audit_log_question: bool = True

    service_name: str = "day2b-agentic-document-intelligence-api"
    openai_model_id: str = "day2b-agentic-document-intelligence"


settings = Settings()
