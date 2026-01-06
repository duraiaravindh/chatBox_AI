"""
config.py - Application Configuration

Loads environment variables and provides centralized configuration
for database, security, and application settings.
"""

from pydantic import BaseSettings
from typing import Optional, List
import os


class Settings(BaseSettings):
    """Application configuration from environment variables."""
    
    # Application
    APP_NAME: str = "LandScore AI Query Engine"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False
    
    # Database Configuration
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "landscore"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    
    # Server
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 3001
    
    # Security
    MAX_QUERY_LIMIT: int = 100
    DB_STATEMENT_TIMEOUT_MS: int = 5000  # 5 second timeout per query
    RATE_LIMIT_REQUESTS: int = 10  # requests per window
    RATE_LIMIT_WINDOW_SECONDS: int = 60  # time window
    ENABLE_CORS: bool = True
    CORS_ORIGINS_STR: str = "http://localhost:5173,http://localhost:3000"
    
    # LLM Configuration (optional)
    ENABLE_LLM: bool = False
    LLM_PROVIDER: Optional[str] = None  # "openai", "anthropic", etc.
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: Optional[str] = None
    LLM_NORMALIZE_ENABLED: bool = False  # Allow LLM to normalize text
    LLM_EXPLAIN_ENABLED: bool = False  # Allow LLM to explain results
    
    class Config:
        env_file = ".env"
        case_sensitive = True
    
    @property
    def cors_origins(self) -> List[str]:
        """Parse CORS origins from comma-separated string."""
        return [origin.strip() for origin in self.CORS_ORIGINS_STR.split(",") if origin.strip()]


# Singleton instance
settings = Settings()


@property
def database_url() -> str:
    """Build PostgreSQL connection URL."""
    return (
        f"postgresql://{settings.DB_USER}:{settings.DB_PASSWORD}@"
        f"{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}"
    )
