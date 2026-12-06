
import time
import logging
from html import escape

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from gothic_twitch.twitch.oauth import (
    create_authorization,
    exchange_code,
    validate_token,
    get_twitch_user,
)

from gothic_twitch.twitch.accounts import (
    save_account,
    get_accounts,
    remove_account,
)

# ---------------------------------------------------------
# LOGGING
# ---------------------------------------------------------

logger = logging.getLogger(__name__)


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
            "profile_image_url": account.get(
                "profile_image_url"
            ),
            "connected_at": account.get("connected_at"),
        }
        for account in accounts
    ]

    return {
        "connected": len(public_accounts) > 0,
        "accounts": public_accounts,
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

        # -------------------------------------------------
        # 1. EXCHANGE AUTHORIZATION CODE
        # -------------------------------------------------

        logger.info("Exchanging Twitch authorization code")

        token_data = await exchange_code(
            code,
            pending,
        )

        access_token = token_data["access_token"]

        # -------------------------------------------------
        # 2. VALIDATE ACCESS TOKEN
        # -------------------------------------------------

        logger.info("Validating Twitch access token")

        validation = await validate_token(
            access_token,
        )

        # -------------------------------------------------
        # 3. GET TWITCH USER
        # -------------------------------------------------

        logger.info("Retrieving Twitch account information")

        user = await get_twitch_user(
            access_token,
        )

        # -------------------------------------------------
        # 4. VERIFY ACCOUNT IDENTITY
        # -------------------------------------------------

        if validation.get("user_id") != user.get("id"):
            raise RuntimeError(
                "Twitch account validation failed."
            )

        if validation.get("login", "").lower() != user.get(
            "login",
            "",
        ).lower():

            raise RuntimeError(
                "Twitch account identity mismatch."
            )

        # -------------------------------------------------
        # 5. PREPARE ACCOUNT DATA
        # -------------------------------------------------

        account_data = {
            "user_id": user["id"],
            "login": user["login"],
            "display_name": user["display_name"],
            "profile_image_url": user.get("profile_image_url"),

            "access_token": access_token,
            "refresh_token": token_data.get("refresh_token"),
            "expires_in": token_data.get("expires_in"),

            "scopes": token_data.get("scope", []),
            "connected_at": int(time.time()),
        }

        # -------------------------------------------------
        # 6. SAVE ACCOUNT
        # -------------------------------------------------

        logger.info("Saving Twitch account to credential storage")

        save_account(
            user["id"],
            account_data,
        )

        logger.info(
            "Twitch account successfully connected: %s",
            user["login"],
        )

    except Exception:

        # Log the actual error locally.
        # Never log access tokens or refresh tokens.

        logger.exception(
            "Twitch OAuth callback failed"
        )

        raise HTTPException(
            status_code=502,
            detail="Twitch authentication could not be completed.",
        )

    # -----------------------------------------------------
    # 7. SUCCESS PAGE
    # -----------------------------------------------------

    display_name = escape(
        user["display_name"]
    )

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

                <p>
                    Your account credentials have been saved.
                </p>

                <p>
                    You can close this browser window.
                </p>

            </div>

        </body>
        </html>
        """
    )
