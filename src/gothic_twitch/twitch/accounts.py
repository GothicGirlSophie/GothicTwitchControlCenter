import json
import time

import keyring


SERVICE_NAME = "GothicTwitchControlCenter"
ACCOUNT_INDEX_KEY = "__account_index__"


def _get_account_ids() -> list[str]:
    """Return all registered Twitch account IDs."""
    data = keyring.get_password(
        SERVICE_NAME,
        ACCOUNT_INDEX_KEY,
    )

    if not data:
        return []

    try:
        account_ids = json.loads(data)
        return account_ids if isinstance(account_ids, list) else []
    except json.JSONDecodeError:
        return []


def _save_account_ids(account_ids: list[str]) -> None:
    """Persist the account ID index."""
    keyring.set_password(
        SERVICE_NAME,
        ACCOUNT_INDEX_KEY,
        json.dumps(sorted(set(account_ids))),
    )


def save_account(user_id: str, account_data: dict) -> None:
    """Save account tokens and metadata in the OS credential store."""
    keyring.set_password(
        SERVICE_NAME,
        user_id,
        json.dumps(account_data),
    )

    account_ids = _get_account_ids()

    if user_id not in account_ids:
        account_ids.append(user_id)

    _save_account_ids(account_ids)


def get_account(user_id: str) -> dict | None:
    """Retrieve account information and tokens."""
    data = keyring.get_password(
        SERVICE_NAME,
        user_id,
    )

    if not data:
        return None

    try:
        account = json.loads(data)
    except json.JSONDecodeError:
        return None

    return account if isinstance(account, dict) else None


def update_account_tokens(user_id: str, token_data: dict) -> dict:
    """
    Replace stored Twitch tokens while preserving account metadata.

    Twitch may rotate the refresh token. Therefore, the returned refresh
    token is saved together with the new access token in one keyring write.
    """
    account = get_account(user_id)

    if account is None:
        raise KeyError(f"Twitch account {user_id} is not stored.")

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_in = token_data.get("expires_in")

    if not access_token or not refresh_token:
        raise ValueError(
            "Twitch refresh response must contain access and refresh tokens."
        )

    if not isinstance(expires_in, (int, float)) or expires_in <= 0:
        raise ValueError(
            "Twitch refresh response contains an invalid expires_in value."
        )

    account["access_token"] = access_token
    account["refresh_token"] = refresh_token
    account["expires_in"] = int(expires_in)
    account["expires_at"] = int(time.time()) + int(expires_in)

    if "scope" in token_data:
        account["scopes"] = token_data["scope"]

    if "token_type" in token_data:
        account["token_type"] = token_data["token_type"]

    # One credential-store write replaces the old token pair together.
    keyring.set_password(
        SERVICE_NAME,
        user_id,
        json.dumps(account),
    )

    return account


def get_accounts() -> list[dict]:
    """Retrieve all registered Twitch accounts."""
    accounts = []

    for user_id in _get_account_ids():
        account = get_account(user_id)

        if account:
            accounts.append(account)

    return accounts


def remove_account(user_id: str) -> None:
    """Remove a connected Twitch account."""
    try:
        keyring.delete_password(
            SERVICE_NAME,
            user_id,
        )
    except keyring.errors.PasswordDeleteError:
        pass

    account_ids = _get_account_ids()

    if user_id in account_ids:
        account_ids.remove(user_id)
        _save_account_ids(account_ids)
