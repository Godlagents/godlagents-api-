from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://solf:solfpass@localhost:5432/solfdb"
    redis_url: str = "redis://localhost:6379"
    anthropic_api_key: str = ""
    solana_rpc_url: str = "https://api.devnet.solana.com"
    solana_program_id: str = ""
    secret_key: str = "change-me"
    fee_bps: int = 250
    min_stake: int = 1_000_000  # lamports

    class Config:
        env_file = ".env"


settings = Settings()
