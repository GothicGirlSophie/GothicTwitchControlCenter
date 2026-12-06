# Architecture

## Project overview

Gothic Twitch Control Center is a Windows desktop control application with a local FastAPI backend. The desktop interface is built with PySide6.

The current implementation includes:

- A PySide6 desktop shell and dashboard
- A FastAPI backend
- Twitch OAuth authorization using PKCE
- Twitch account metadata and token storage through Python `keyring`
- A local endpoint used by the dashboard to display connected account status

## Source layout

```text
src/
└── gothic_twitch/
    ├── api/
    │   └── main.py
    ├── core/
    ├── desktop/
    │   ├── main_window.py
    │   └── run.py
    └── twitch/
        ├── accounts.py
        ├── config.py
        ├── oauth.py
        └── pkce.py
```

Other top-level directories such as `assets`, `config`, `frontend`, `scripts`, `tests`, and `docs` are reserved for project resources and future development. Their presence does not mean the corresponding features are implemented.

## Runtime components

### Desktop application

`gothic_twitch.desktop.run` creates the Qt application and opens `MainWindow`.

`main_window.py` contains the current navigation shell and dashboard. It opens the local Twitch authorization URL in the system browser and periodically requests account status from the backend using a worker thread.

### API backend

`gothic_twitch.api.main` defines the FastAPI application and routes for health checks and Twitch OAuth.

The desktop application currently expects the backend at:

`http://127.0.0.1:8000`

### Twitch integration

- `config.py`: Twitch application configuration and endpoint constants
- `pkce.py`: PKCE verifier, challenge, and OAuth state generation
- `oauth.py`: authorization URL creation, authorization-code exchange, token validation, and user lookup
- `accounts.py`: account persistence through `keyring`

## Account storage

Account data is stored via the operating-system credential-store integration provided by `keyring`. The dashboard status route exposes only selected account metadata. Access and refresh tokens must not be returned by public status endpoints or written to application logs.

## Current limitations

- The backend and desktop application must be started separately.
- Pending OAuth state is held in process memory and is lost when the backend restarts.
- The current dashboard displays the first connected account rather than offering full multi-account selection.
- OBS, overlays, alerts, chat, notifications, and scheduling pages are currently placeholders.
