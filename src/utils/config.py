import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    voisen_api_url: str
    voisen_api_key: str
    voisen_webhook_secret: str
    internal_secret: str
    # e.g. https://<project-ref>.supabase.co/functions/v1
    gateway_url: str


def create_config() -> Config:
    """The config from the env vars. A missing one raises KeyError, so the
    app stops at startup and not on the first call."""
    return Config(
        voisen_api_url=os.environ["VOISEN_API_URL"].rstrip("/"),
        voisen_api_key=os.environ["VOISEN_API_KEY"],
        voisen_webhook_secret=os.environ["VOISEN_WEBHOOK_SECRET"],
        internal_secret=os.environ["INTERNAL_SECRET"],
        gateway_url=os.environ["GATEWAY_URL"].rstrip("/"),
    )
