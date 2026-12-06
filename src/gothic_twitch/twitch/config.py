
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class TwitchConfig:
    client_id: str
    redirect_uri: str
    authorize_url: str = "https://id.twitch.tv/oauth2/authorize"
    token_url: str = "https://id.twitch.tv/oauth2/token"
    validate_url: str = "https://id.twitch.tv/oauth2/validate"
    users_url: str = "https://api.twitch.tv/helix/users"

    scopes: tuple[str, ...] = (
        "channel:manage:broadcast",
    )


def get_twitch_config() -> TwitchConfig:
    client_id = os.getenv("TWITCH_CLIENT_ID", "").strip()

    if not client_id:
        raise RuntimeError(
            "TWITCH_CLIENT_ID is missing from .env"
        )

    return TwitchConfig(
        client_id=client_id,
        redirect_uri=os.getenv(
            "TWITCH_REDIRECT_URI",
            "http://localhost:8000/auth/twitch/callback",
        ).strip(),
    )
