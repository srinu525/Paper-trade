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
    


    # Ensure data dir exists
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

settings = Settings()
