from __future__ import annotations

import os
from pathlib import Path

class Settings:
    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "5000"))

    # CORS - Allow all origins for development
    FRONTEND_ORIGINS = ["*"]  # Allow all origins for development

    # Instruments
    INSTRUMENTS_CSV: str = os.getenv("INSTRUMENTS_CSV", "./instruments.csv")
    OPENAPI_SCRIP_URL: str = os.getenv(
        "OPENAPI_SCRIP_URL",
        "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json",
    )

    # Auth / DB
    DB_PATH: str = os.getenv("DB_PATH", str(Path(__file__).parent.parent / "data" / "app.db"))
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-me")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "360"))  # 6 hours


    # Strong-uptrend scanner
    SCANNER_LOOKBACK_DAYS: int = int(os.getenv("SCANNER_LOOKBACK_DAYS", "500"))    # calendar days backfilled per symbol
    SCANNER_MIN_BARS: int = int(os.getenv("SCANNER_MIN_BARS", "210"))              # min candles to judge EMA200/RS
    SCANNER_MIN_PRICE: float = float(os.getenv("SCANNER_MIN_PRICE", "20"))
    SCANNER_MIN_AVG_VALUE_CR: float = float(os.getenv("SCANNER_MIN_AVG_VALUE_CR", "5"))
    SCANNER_NEAR_HIGH_PCT: float = float(os.getenv("SCANNER_NEAR_HIGH_PCT", "0.95"))
    SCANNER_RSI_MIN: float = float(os.getenv("SCANNER_RSI_MIN", "55"))
    SCANNER_RSI_MAX: float = float(os.getenv("SCANNER_RSI_MAX", "75"))
    SCANNER_RS_MIN: float = float(os.getenv("SCANNER_RS_MIN", "1.0"))
    SCANNER_VOL_BUMP: float = float(os.getenv("SCANNER_VOL_BUMP", "1.5"))
    SCANNER_WORKERS: int = int(os.getenv("SCANNER_WORKERS", "4"))
    


    # Ensure data dir exists
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

settings = Settings()
