
import base64
import hashlib
import secrets


def generate_code_verifier() -> str:
    """
    Generate a cryptographically secure PKCE verifier.
    """
    return secrets.token_urlsafe(64)


def generate_code_challenge(verifier: str) -> str:
    """
    Generate an S256 PKCE code challenge.
    """
    digest = hashlib.sha256(
        verifier.encode("ascii")
    ).digest()

    return base64.urlsafe_b64encode(
        digest
    ).decode("ascii").rstrip("=")


def generate_state() -> str:
    """
    Generate a CSRF protection state.
    """
    return secrets.token_urlsafe(32)
