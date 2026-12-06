
import json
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

    return json.loads(data)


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
