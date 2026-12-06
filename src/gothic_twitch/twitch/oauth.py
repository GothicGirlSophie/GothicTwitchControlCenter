import logging

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from gothic_twitch.twitch.config import get_twitch_config
from gothic_twitch.twitch.pkce import (
    generate_code_challenge,
    generate_code_verifier,
    generate_state,
)


logger = logging.getLogger(__name__)


@dataclass
class PendingAuthorization:
    state: str
    verifier: str
    redirect_uri: str


def _read_token_response(response: httpx.Response, operation: str) -> dict:
    """Parse a Twitch token response without logging credentials."""

    if response.is_error:
        error_code = "unknown_error"
        error_message = "No additional error information provided."

        try:
            error_data = response.json()
            error_code = error_data.get("error", error_code)
            error_message = error_data.get("message", error_message)
        except ValueError:
            pass

        logger.error(
            "Twitch %s failed. HTTP status: %s | Error: %s | Message: %s",
            operation,
            response.status_code,
            error_code,
            error_message,
        )

        raise RuntimeError(
            f"Twitch {operation} failed: {error_code} - {error_message}"
        )

    try:
        token_data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            "Twitch returned an invalid token response."
        ) from exc

    if not token_data.get("access_token"):
        raise RuntimeError(
            "Twitch token response did not contain an access token."
        )

    return token_data


def create_authorization() -> tuple[str, PendingAuthorization]:
    config = get_twitch_config()

    verifier = generate_code_verifier()
    challenge = generate_code_challenge(verifier)
    state = generate_state()

    params = {
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(config.scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }

    authorization_url = (
        f"{config.authorize_url}?{urlencode(params)}"
    )

    pending = PendingAuthorization(
        state=state,
        verifier=verifier,
        redirect_uri=config.redirect_uri,
    )

    logger.info("Created Twitch PKCE authorization request")

    return authorization_url, pending


async def exchange_code(
    code: str,
    pending: PendingAuthorization,
) -> dict:
    config = get_twitch_config()

    payload = {
        "client_id": config.client_id,
        "code": code,
        "code_verifier": pending.verifier,
        "grant_type": "authorization_code",
        "redirect_uri": pending.redirect_uri,
    }

    logger.info("Sending authorization code to Twitch token endpoint")
    logger.info("OAuth redirect URI: %s", pending.redirect_uri)
    logger.info("PKCE verifier length: %s", len(pending.verifier))

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            config.token_url,
            data=payload,
        )

    token_data = _read_token_response(response, "token exchange")

    if not token_data.get("refresh_token"):
        raise RuntimeError(
            "Twitch token response did not contain a refresh token."
        )

    logger.info("Twitch token exchange successful")

    return token_data


async def refresh_access_token(refresh_token: str) -> dict:
    """
    Exchange a Twitch user refresh token for a new token pair.

    For this application's Public client type, Twitch does not require
    a client secret. httpx form-encodes the refresh token in the request.
    The caller must persist BOTH returned tokens because Twitch can rotate
    the refresh token during a successful refresh.
    """

    if not refresh_token or not refresh_token.strip():
        raise ValueError("A Twitch refresh token is required.")

    config = get_twitch_config()

    payload = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": config.client_id,
    }

    logger.info("Refreshing Twitch user access token")

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            config.token_url,
            data=payload,
        )

    token_data = _read_token_response(response, "token refresh")

    if not token_data.get("refresh_token"):
        raise RuntimeError(
            "Twitch refresh response did not contain a replacement refresh token."
        )

    logger.info("Twitch access token refreshed successfully")

    return token_data


async def validate_token(access_token: str) -> dict:
    config = get_twitch_config()

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            config.validate_url,
            headers={
                "Authorization": f"OAuth {access_token}"
            },
        )

        response.raise_for_status()
        data = response.json()

    if data.get("client_id") != config.client_id:
        raise RuntimeError(
            "Token belongs to a different Twitch application."
        )

    return data


async def get_twitch_user(access_token: str) -> dict:
    config = get_twitch_config()

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            config.users_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Client-Id": config.client_id,
            },
        )

        response.raise_for_status()
        data = response.json()

    users = data.get("data", [])

    if not users:
        raise RuntimeError(
            "No Twitch user returned."
        )

    return users[0]
