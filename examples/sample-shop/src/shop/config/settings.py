"""Settings read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_path: str = ":memory:"
    signing_key: str = "development-only"
    token_lifetime_seconds: int = 900
    webhook_key: str = "development-only"
    mail_sender: str = "shop@example.com"


def load_settings(environ: dict[str, str] | None = None) -> Settings:
    source = os.environ if environ is None else environ
    defaults = Settings()
    return Settings(
        database_path=source.get("SHOP_DATABASE_PATH", defaults.database_path),
        signing_key=source.get("SHOP_SIGNING_KEY", defaults.signing_key),
        token_lifetime_seconds=int(
            source.get("SHOP_TOKEN_LIFETIME", defaults.token_lifetime_seconds)
        ),
        webhook_key=source.get("SHOP_WEBHOOK_KEY", defaults.webhook_key),
        mail_sender=source.get("SHOP_MAIL_SENDER", defaults.mail_sender),
    )
