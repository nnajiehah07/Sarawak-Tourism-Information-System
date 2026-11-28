"""Application configuration (read once by SystemBootstrapper, Stage 1)."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    """Runtime settings shared by the whole system."""
    db_path: str = "tourism.db"          # SQLite file used by DataStore
    hold_minutes: int = 15               # unpaid booking hold length (DA2)
    payment_secret: str = "dev-secret"   # signs simulated payment notifications (DA4)
    secret_key: str = "dev-session-key"  # Flask session key
    hold_check_seconds: int = 30         # periodic expiry interval


def load_config() -> AppConfig:
    """Build the configuration, letting environment variables override defaults."""
    return AppConfig(
        db_path=os.environ.get("TOURISM_DB", "tourism.db"),
        hold_minutes=int(os.environ.get("HOLD_MINUTES", "15")),
        payment_secret=os.environ.get("PAYMENT_SECRET", "dev-secret"),
        secret_key=os.environ.get("SECRET_KEY", "dev-session-key"),
        hold_check_seconds=int(os.environ.get("HOLD_CHECK_SECONDS", "30")),
    )
