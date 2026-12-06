# Twitch OAuth

## Current flow

The application uses Twitch OAuth 2.0 Authorization Code Flow with PKCE.

1. The desktop application opens `http://127.0.0.1:8000/auth/twitch/start`.
2. The backend creates an OAuth state value and PKCE verifier/challenge.
3. The browser is redirected to Twitch's authorization page.
4. Twitch redirects the browser to the configured callback with an authorization code and state.
5. The backend verifies the state and exchanges the code using the PKCE verifier.
6. The backend validates the access token with Twitch.
7. The backend retrieves the Twitch user profile and checks that the validated identity matches the returned user.
8. The account information and tokens are saved through `keyring`.
9. The desktop dashboard retrieves safe account metadata from the status endpoint.

## Redirect URI

The current local redirect URI is:

`http://127.0.0.1:8000/auth/twitch/callback`

It must match the redirect URI configured in the Twitch Developer Console and the application's `.env` file.

## Scopes

The current configured scope is:

- `channel:manage:broadcast`

Only request scopes required by implemented features. Add further scopes when the corresponding feature is designed and tested.

## Security notes

- The OAuth state value helps protect the authorization flow against request forgery.
- PKCE binds the authorization-code exchange to the initiating client flow.
- Access and refresh tokens are stored using `keyring`.
- Never commit `.env`, access tokens, refresh tokens, or client secrets.
- Never log token values.
- Status endpoints must return only the account information required by the UI.

## Current limitations and future work

- Pending authorization sessions are currently stored in backend process memory and expire after ten minutes.
- Automatic refresh-token handling is not yet documented as implemented; it remains a future task.
- Multi-account selection and disconnect controls in the desktop UI are future work.
