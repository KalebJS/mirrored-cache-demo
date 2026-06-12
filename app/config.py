from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    remote_db_url: str = "postgresql+psycopg://demo:demo123@localhost:5432/production"
    local_db_url: str = "sqlite:///./cache.db"

settings = Settings()
