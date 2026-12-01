import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "ChessMentor"
    
    # Database
    DATABASE_URL: str = "sqlite:///./chess.db"  # для PostgreSQL: postgresql://user:password@host:5432/db
    
    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Engine Settings
    STOCKFISH_PATH: str = os.getenv("STOCKFISH_PATH", "/opt/homebrew/bin/stockfish")
    STOCKFISH_DEPTH: int = 12
    STOCKFISH_TIME_LIMIT: float = 0.08
    STOCKFISH_THREADS: int = 2
    STOCKFISH_HASH_MB: int = 128
    # Сколько полуходов партии проверять движком (160 = первые 80 ходов). Больше — дольше анализ.
    STOCKFISH_MAX_PLIES: int = 160
    
    # External APIs
    LICHESS_API_TOKEN: str = ""
    CHESSCOM_USER_AGENT: str = "ChessMentor/1.0 (student project)"  # добавьте свой email для связи
    
    # LLM
    LLM_PROVIDER: str = "openai" # "openai" | "anthropic"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-20241022"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
