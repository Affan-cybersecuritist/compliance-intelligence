import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "AFFINEX Enterprise Compliance Intelligence"
    VERSION: str = "1.0.0"

    # LLM Settings
    LLM_PROVIDER: str = os.environ.get("LLM_PROVIDER", "ollama")
    ANTHROPIC_MODEL: str = "claude-sonnet-4-6"
    OLLAMA_MODEL: str = os.environ.get("OLLAMA_MODEL", "llama3.2")
    ANTHROPIC_API_KEY: str | None = os.environ.get("ANTHROPIC_API_KEY")
    GROQ_MODEL: str = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    GROQ_API_KEY: str | None = os.environ.get("GROQ_API_KEY")

    # Retrieval Settings
    RETRIEVAL_METHOD: str = os.environ.get("RETRIEVAL_METHOD", "hybrid")
    EMBEDDING_MODEL: str = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    CHUNK_SIZE: int = 800
    
    # Biometric Settings
    FACE_DESCRIPTOR_LENGTH: int = 128
    DEFAULT_MODEL_VERSION: str = "v1"
    DEFAULT_COSINE_THRESHOLD: float = 0.95
    DEFAULT_DISTANCE_THRESHOLD: float = 0.60
    
    # System Settings
    MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024
    CONCURRENCY_LIMIT: int = 6

    class Config:
        env_file = ".env"

settings = Settings()
