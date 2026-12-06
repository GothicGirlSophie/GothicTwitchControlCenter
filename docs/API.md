# Local API

The API is provided by the FastAPI application in `src/gothic_twitch/api/main.py`.

Base URL for local development:

`http://127.0.0.1:8000`

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Basic application information and version |
| GET | `/health` | Backend health check |
| GET | `/auth/twitch/start` | Begin Twitch OAuth and redirect the browser to Twitch |
| GET | `/auth/twitch/callback` | Handle Twitch's OAuth callback |
| GET | `/auth/twitch/status` | Return connected-account status and safe account metadata |

## `GET /`

Returns basic service information, including application name, version, and online status.

## `GET /health`

Returns a simple health response for the backend.

## `GET /auth/twitch/start`

Creates an authorization session and redirects the browser to Twitch. The backend stores the OAuth state and PKCE verifier temporarily in process memory.

## `GET /auth/twitch/callback`

Handles the redirect from Twitch. The route validates the state, exchanges the authorization code, validates the resulting token, retrieves the Twitch user, checks identity consistency, and saves the account.

The callback returns an HTML success page when the connection succeeds. Errors are returned without exposing token values.

## `GET /auth/twitch/status`

Returns a `connected` boolean and an `accounts` array containing public account metadata such as user ID, login, display name, profile image URL, and connection timestamp.

Access and refresh tokens must never be included in this response.

## API stability

These routes are part of the current alpha implementation and may change as authentication, account management, and desktop/backend lifecycle handling evolve.
