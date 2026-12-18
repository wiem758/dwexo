from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # =========================================================
    # APPLICATION
    # =========================================================

    APP_NAME: str = "MCP Server — DWEXO Finance"

    APP_VERSION: str = "2.0.0"

    DEBUG: bool = True

    HOST: str = "0.0.0.0"

    PORT: int = 8001


    # =========================================================
    # MCP SERVER
    # =========================================================

    MCP_API_KEY: str = "dev-secret-key"

    MCP_SERVER_URL: str = "http://localhost:8001"


    # =========================================================
    # DWEXO API
    # =========================================================

    DWEXO_API_URL: str = (
        "https://cloud.dwexo.com/dwexo-erp"
    )

    # Bearer Token utilisé pour appeler DWEXO
    DWEXO_TOKEN: str = ""


    # =========================================================
    # HTTP
    # =========================================================

    HTTP_TIMEOUT: float = 30.0


    # =========================================================
    # SUPPLIER INVOICE RISK CONTROLS (JSON environment override)
    # =========================================================

    FRAUD_RISK_CONFIGURATION: dict[str, int | float] = Field(
        default_factory=dict,
    )


    # =========================================================
    # CORS
    # =========================================================

    ALLOW_ORIGINS: str = "*"


    # =========================================================
    # PYDANTIC SETTINGS
    # =========================================================

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


# =============================================================
# SINGLETON
# =============================================================

settings = Settings()