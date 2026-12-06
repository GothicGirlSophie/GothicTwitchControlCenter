import asyncio
import logging
import os
import time
from contextlib import suppress
from html import escape

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from gothic_twitch.twitch.oauth import (
    create_authorization,
    exchange_code,
    validate_token,
    get_twitch_user,
    refresh_access_token,
)

from gothic_twitch.twitch.accounts import (
    save_account,
    get_accounts,
    remove_account,
    update_account_tokens,
)

from gothic_twitch.twitch.api import TwitchAPI, TwitchAPIError
from pydantic import BaseModel


# ---------------------------------------------------------
# LOGGING
# ---------------------------------------------------------

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# TOKEN REFRESH SETTINGS
# ---------------------------------------------------------

TOKEN_REFRESH_INTERVAL = 60
TOKEN_REFRESH_BUFFER = 300
TOKEN_REFRESH_RETRY_DELAY = 300
DEV_REFRESH_ENABLED = (
    os.getenv("GOTHIC_TWITCH_ENABLE_DEV_REFRESH", "").strip().lower()
    in {"1", "true", "yes", "on"}
)

_refresh_task: asyncio.Task | None = None
_refresh_retry_after: dict[str, float] = {}
_account_refresh_locks: dict[str, asyncio.Lock] = {}


# ---------------------------------------------------------
# APPLICATION
# ---------------------------------------------------------

app = FastAPI(
    title="Gothic Twitch Control Center",
    description="Central streaming control system",
    version="1.0.0-alpha.2",
)


# ---------------------------------------------------------
# OAUTH SESSION STORAGE
# ---------------------------------------------------------

# Temporary in-memory OAuth sessions.
# This is intended for the first local development version.

pending_authorizations = {}

AUTH_TIMEOUT = 600


# ---------------------------------------------------------
# TWITCH HELIX API
# ---------------------------------------------------------

class ChannelUpdateRequest(BaseModel):
    """Fields that may be changed on a Twitch channel."""

    title: str | None = None
    game_id: str | None = None
    language: str | None = None
    delay: int | None = None


def _find_twitch_account(user_id: str) -> dict:
    """Find a locally connected Twitch account by its user ID."""
    account = next(
        (
            item for item in get_accounts()
            if item.get("user_id") == user_id
        ),
        None,
    )
    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Twitch account not found.",
        )
    return account


async def _get_twitch_api_for_account(user_id: str) -> tuple[dict, TwitchAPI]:
    """Return an account and Helix client, refreshing its token if needed."""
    account = _find_twitch_account(user_id)

    # Reuse the existing refresh flow. It only contacts Twitch when the
    # access token is within the configured refresh buffer.
    account = await _refresh_one_twitch_account(user_id)

    access_token = account.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=409,
            detail="No Twitch access token is stored for this account.",
        )

    return account, TwitchAPI(access_token)


# ---------------------------------------------------------
# AUTOMATIC TWITCH TOKEN REFRESH
# ---------------------------------------------------------

def _get_account_expiry(account: dict) -> int | None:
    """Return the stored token expiry timestamp, if available."""
    expires_at = account.get("expires_at")
    if expires_at is not None:
        try:
            return int(expires_at)
        except (TypeError, ValueError):
            return None

    # Compatibility with accounts saved before expires_at was added.
    connected_at = account.get("connected_at")
    expires_in = account.get("expires_in")

    try:
        if connected_at is not None and expires_in is not None:
            return int(connected_at) + int(expires_in)
    except (TypeError, ValueError):
        return None

    return None


def _get_account_refresh_lock(user_id: str) -> asyncio.Lock:
    """Return one shared refresh lock per Twitch account."""
    if user_id not in _account_refresh_locks:
        _account_refresh_locks[user_id] = asyncio.Lock()
    return _account_refresh_locks[user_id]


async def _refresh_one_twitch_account(
    user_id: str,
    *,
    force: bool = False,
) -> dict:
    """Refresh and validate one account, persisting rotated tokens safely."""
    async with _get_account_refresh_lock(user_id):
        account = next(
            (
                item for item in get_accounts()
                if item.get("user_id") == user_id
            ),
            None,
        )
        if account is None:
            raise HTTPException(
                status_code=404,
                detail="Twitch account not found.",
            )

        refresh_token = account.get("refresh_token")
        if not refresh_token:
            raise HTTPException(
                status_code=409,
                detail="No refresh token is stored for this Twitch account.",
            )

        if not force:
            expires_at = _get_account_expiry(account)
            if expires_at is None or expires_at > time.time() + TOKEN_REFRESH_BUFFER:
                return account

            if _refresh_retry_after.get(user_id, 0) > time.time():
                return account

        logger.info(
            "Refreshing Twitch access token for account %s",
            account.get("login", user_id),
        )

        token_data = await refresh_access_token(refresh_token)

        # Twitch may rotate refresh tokens. Persist both new tokens together
        # immediately so the newly issued refresh token is not lost.
        updated_account = update_account_tokens(user_id, token_data)
        if not updated_account:
            raise RuntimeError("Could not save refreshed Twitch credentials.")

        # Keep a non-secret timestamp for the desktop connection overview.
        updated_account["last_refreshed_at"] = int(time.time())
        save_account(user_id, updated_account)

        _refresh_retry_after.pop(user_id, None)

        # Validate the new access token after persisting the rotated token pair.
        validation = await validate_token(updated_account["access_token"])
        if validation.get("user_id") != user_id:
            raise RuntimeError("Refreshed Twitch token belongs to another account.")

        logger.info(
            "Twitch access token refreshed and validated for account %s",
            account.get("login", user_id),
        )
        return updated_account


async def refresh_expiring_twitch_accounts() -> None:
    """Refresh saved Twitch access tokens shortly before they expire."""
    now = time.time()

    for account in get_accounts():
        user_id = account.get("user_id")
        if not user_id:
            continue

        expires_at = _get_account_expiry(account)
        if expires_at is None or expires_at > now + TOKEN_REFRESH_BUFFER:
            continue

        if _refresh_retry_after.get(user_id, 0) > now:
            continue

        try:
            await _refresh_one_twitch_account(user_id)
        except Exception:
            # Never log access tokens or refresh tokens.
            # A temporary network failure must not delete stored credentials.
            _refresh_retry_after[user_id] = (
                time.time() + TOKEN_REFRESH_RETRY_DELAY
            )
            logger.exception(
                "Twitch token refresh failed for account %s; retry scheduled",
                account.get("login", user_id),
            )


async def _token_refresh_loop() -> None:
    """Background loop that checks connected accounts once per minute."""
    while True:
        try:
            await refresh_expiring_twitch_accounts()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Unexpected error in Twitch token refresh loop")

        await asyncio.sleep(TOKEN_REFRESH_INTERVAL)


@app.on_event("startup")
async def start_token_refresh_task() -> None:
    global _refresh_task

    if _refresh_task is None or _refresh_task.done():
        _refresh_task = asyncio.create_task(_token_refresh_loop())
        logger.info("Automatic Twitch token refresh task started")
        logger.info(
            "Development token refresh endpoint: %s",
            "ENABLED" if DEV_REFRESH_ENABLED else "DISABLED",
        )


@app.on_event("shutdown")
async def stop_token_refresh_task() -> None:
    global _refresh_task

    if _refresh_task is not None:
        _refresh_task.cancel()
        with suppress(asyncio.CancelledError):
            await _refresh_task
        _refresh_task = None
        logger.info("Automatic Twitch token refresh task stopped")


# ---------------------------------------------------------
# GENERAL ROUTES
# ---------------------------------------------------------

@app.get("/")
async def root():
    return {
        "application": "Gothic Twitch Control Center",
        "version": "1.0.0-alpha.2",
        "status": "online",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "backend",
    }


# ---------------------------------------------------------
# TWITCH ACCOUNT STATUS
# ---------------------------------------------------------

@app.get("/auth/twitch/status")
async def twitch_account_status():
    accounts = get_accounts()

    # Only expose public account information.
    # Never return access or refresh tokens.
    public_accounts = [
        {
            "user_id": account["user_id"],
            "login": account["login"],
            "display_name": account["display_name"],
            "profile_image_url": account.get("profile_image_url"),
            "connected_at": account.get("connected_at"),
            "expires_at": _get_account_expiry(account),
            "last_refreshed_at": account.get("last_refreshed_at"),
        }
        for account in accounts
    ]

    return {
        "connected": len(public_accounts) > 0,
        "accounts": public_accounts,
    }


# ---------------------------------------------------------
# TWITCH HELIX: STREAM STATUS
# ---------------------------------------------------------

@app.get("/twitch/stream")
async def twitch_stream_status(user_id: str):
    """Return the live stream data for a connected Twitch account."""
    _, twitch_api = await _get_twitch_api_for_account(user_id)

    try:
        stream = await twitch_api.get_stream(user_id)
    except TwitchAPIError as exc:
        logger.warning("Twitch stream lookup failed for account %s: %s", user_id, exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "user_id": user_id,
        "is_live": stream is not None,
        "stream": stream,
    }


# ---------------------------------------------------------
# TWITCH HELIX: CHANNEL INFORMATION
# ---------------------------------------------------------

@app.get("/twitch/channel")
async def twitch_channel_information(user_id: str):
    """Return title, category and language for a connected channel."""
    _, twitch_api = await _get_twitch_api_for_account(user_id)

    try:
        channel = await twitch_api.get_channel_information(user_id)
    except TwitchAPIError as exc:
        logger.warning("Twitch channel lookup failed for account %s: %s", user_id, exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "user_id": user_id,
        "channel": channel,
    }


# ---------------------------------------------------------
# TWITCH HELIX: SEARCH CATEGORIES
# ---------------------------------------------------------

@app.get("/twitch/categories")
async def search_twitch_categories(
    user_id: str,
    query: str = Query(min_length=1, max_length=100),
):
    """Search Twitch games/categories for the desktop category selector."""
    _, twitch_api = await _get_twitch_api_for_account(user_id)

    try:
        categories = await twitch_api.search_categories(query, first=20)
    except TwitchAPIError as exc:
        logger.warning(
            "Twitch category search failed for account %s: %s", user_id, exc
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "user_id": user_id,
        "categories": categories,
    }


# ---------------------------------------------------------
# TWITCH HELIX: UPDATE CHANNEL INFORMATION
# ---------------------------------------------------------

@app.patch("/twitch/channel")
async def update_twitch_channel_information(
    user_id: str,
    update: ChannelUpdateRequest,
):
    """Update the title, category, language and/or stream delay."""
    _, twitch_api = await _get_twitch_api_for_account(user_id)

    try:
        await twitch_api.update_channel_information(
            user_id,
            title=update.title,
            game_id=update.game_id,
            language=update.language,
            delay=update.delay,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TwitchAPIError as exc:
        logger.warning("Twitch channel update failed for account %s: %s", user_id, exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "success": True,
        "user_id": user_id,
        "message": "Twitch channel information updated.",
    }



# ---------------------------------------------------------
# DEVELOPMENT-ONLY TOKEN REFRESH TEST
# ---------------------------------------------------------

if DEV_REFRESH_ENABLED:

    @app.post("/auth/twitch/dev/refresh/{user_id}")
    async def development_refresh_twitch_token(user_id: str):
        """
        Force a real Twitch refresh-token exchange.
        This endpoint is registered only when the development flag is enabled.
        """
        try:
            account = await _refresh_one_twitch_account(
                user_id,
                force=True,
            )
        except HTTPException:
            raise
        except Exception:
            logger.exception(
                "Development Twitch token refresh test failed for account %s",
                user_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Twitch token refresh test failed. Check the backend log.",
            )

        return {
            "success": True,
            "validated": True,
            "message": "Twitch access token refreshed and validated.",
            "user_id": account["user_id"],
            "login": account["login"],
            "expires_at": account.get("expires_at"),
        }


# ---------------------------------------------------------
# TWITCH ACCOUNT DISCONNECT
# ---------------------------------------------------------

@app.delete("/auth/twitch/accounts/{user_id}")
async def disconnect_twitch_account(user_id: str):
    accounts = get_accounts()

    account_exists = any(
        account.get("user_id") == user_id
        for account in accounts
    )

    if not account_exists:
        raise HTTPException(
            status_code=404,
            detail="Twitch account not found.",
        )

    remove_account(user_id)
    _refresh_retry_after.pop(user_id, None)
    _account_refresh_locks.pop(user_id, None)

    logger.info(
        "Twitch account disconnected locally: %s",
        user_id,
    )

    return {
        "success": True,
        "message": "Twitch account disconnected.",
        "user_id": user_id,
    }


# ---------------------------------------------------------
# TWITCH OAUTH START
# ---------------------------------------------------------

@app.get("/auth/twitch/start")
async def twitch_auth_start():
    try:
        authorization_url, pending = create_authorization()

    except RuntimeError as exc:
        logger.exception("Could not create Twitch authorization")
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )

    now = time.time()

    # Remove expired authorization sessions.
    expired = [
        state
        for state, entry in pending_authorizations.items()
        if now - entry["created_at"] > AUTH_TIMEOUT
    ]

    for state in expired:
        pending_authorizations.pop(state, None)

    # Store new authorization session.
    pending_authorizations[pending.state] = {
        "authorization": pending,
        "created_at": now,
    }

    logger.info("Twitch OAuth authorization started")

    return RedirectResponse(
        url=authorization_url,
        status_code=302,
    )


# ---------------------------------------------------------
# TWITCH OAUTH CALLBACK
# ---------------------------------------------------------

@app.get(
    "/auth/twitch/callback",
    response_class=HTMLResponse,
)
async def twitch_auth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
):
    # Validate OAuth state.
    if not state:
        raise HTTPException(
            status_code=400,
            detail="Missing OAuth state.",
        )

    entry = pending_authorizations.pop(state, None)

    if not entry:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired OAuth state.",
        )

    if time.time() - entry["created_at"] > AUTH_TIMEOUT:
        raise HTTPException(
            status_code=400,
            detail="OAuth session expired.",
        )

    # Handle authorization errors.
    if error:
        logger.warning("Twitch authorization was denied: %s", error)

        return HTMLResponse(
            f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Twitch Authorization Failed</title>
            </head>
            <body>
                <h2>Twitch authorization failed</h2>
                <p>{escape(error_description or error)}</p>
            </body>
            </html>
            """,
            status_code=400,
        )

    if not code:
        raise HTTPException(
            status_code=400,
            detail="Missing authorization code.",
        )

    pending = entry["authorization"]

    try:
        # 1. Exchange authorization code.
        logger.info("Exchanging Twitch authorization code")
        token_data = await exchange_code(code, pending)
        access_token = token_data["access_token"]

        # 2. Validate access token.
        logger.info("Validating Twitch access token")
        validation = await validate_token(access_token)

        # 3. Get Twitch user.
        logger.info("Retrieving Twitch account information")
        user = await get_twitch_user(access_token)

        # 4. Verify account identity.
        if validation.get("user_id") != user.get("id"):
            raise RuntimeError("Twitch account validation failed.")

        if validation.get("login", "").lower() != user.get(
            "login", ""
        ).lower():
            raise RuntimeError("Twitch account identity mismatch.")

        # 5. Prepare account data, including its initial expiry timestamp.
        expires_in = int(token_data["expires_in"])
        account_data = {
            "user_id": user["id"],
            "login": user["login"],
            "display_name": user["display_name"],
            "profile_image_url": user.get("profile_image_url"),
            "access_token": access_token,
            "refresh_token": token_data["refresh_token"],
            "expires_in": expires_in,
            "expires_at": int(time.time()) + expires_in,
            "last_refreshed_at": None,
            "scopes": token_data.get("scope", []),
            "connected_at": int(time.time()),
        }

        # 6. Save account.
        logger.info("Saving Twitch account to credential storage")
        save_account(user["id"], account_data)

        _refresh_retry_after.pop(user["id"], None)

        logger.info(
            "Twitch account successfully connected: %s",
            user["login"],
        )

    except Exception:
        # Log the actual error locally, never token values.
        logger.exception("Twitch OAuth callback failed")
        raise HTTPException(
            status_code=502,
            detail="Twitch authentication could not be completed.",
        )

    # 7. Success page.
    display_name = escape(user["display_name"])

    return HTMLResponse(
        f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Gothic Twitch Control Center</title>
            <style>
                body {{
                    background: #0b0910;
                    color: #eee8f5;
                    font-family: Segoe UI, sans-serif;
                    display: grid;
                    place-items: center;
                    min-height: 90vh;
                    margin: 0;
                }}
                .card {{
                    background: #15111e;
                    border: 1px solid #483454;
                    border-radius: 16px;
                    padding: 35px;
                    text-align: center;
                    box-shadow: 0 0 30px rgba(120, 50, 180, 0.15);
                }}
                h1 {{
                    color: #c58bff;
                }}
                h2 {{
                    color: #eee8f5;
                }}
                p {{
                    color: #b7a9c5;
                }}
                .success {{
                    color: #8be28b;
                    font-weight: bold;
                }}
            </style>
        </head>
        <body>
            <div class="card">
                <h1>Twitch Connected!</h1>
                <h2>{display_name}</h2>
                <p class="success">
                    Your Twitch account was connected successfully.
                </p>
                <p>Your account credentials have been saved.</p>
                <p>You can close this browser window.</p>
            </div>
        </body>
        </html>
        """
    )
