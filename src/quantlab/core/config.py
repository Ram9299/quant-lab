from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Data provider keys
    fred_api_key: str = Field(default="", alias="FRED_API_KEY")
    binance_api_key: str = Field(default="", alias="BINANCE_API_KEY")

    # Alpaca Paper Trading
    alpaca_base_url: str = Field(
        default="https://paper-api.alpaca.markets",
        alias="ALPACA_BASE_URL",
    )
    alpaca_api_key: str = Field(default="", alias="ALPACA_API_KEY")
    alpaca_secret_key: str = Field(default="", alias="ALPACA_SECRET_KEY")

    # Storage paths
    duckdb_path: Path = Field(default=Path("data/lake/catalog.duckdb"), alias="DUCKDB_PATH")
    parquet_lake_dir: Path = Field(default=Path("data/lake"), alias="PARQUET_LAKE_DIR")
    state_db_url: str = Field(default="sqlite:///data/state/telemetry.db", alias="STATE_DB_URL")
    etl_audit_log_path: Path = Field(default=Path("logs/etl_audit.log"), alias="ETL_AUDIT_LOG_PATH")

    # API Security & Logging
    operator_token: str = Field(
        default="dev-operator-token-change-in-prod",
        alias="QUANTLAB_OPERATOR_TOKEN",
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        alias="CORS_ORIGINS",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
    
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


settings = Settings()