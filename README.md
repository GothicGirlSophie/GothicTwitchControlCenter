
# Gothic Twitch Control Center

An all-in-one streaming management platform.

## Features

- Twitch API integration
- OBS WebSocket control
- Custom browser overlays
- Follower and subscriber alerts
- Automatic Discord notifications
- Stream management
- Desktop application
- Web dashboard

## Technology

- Python 3.13
- PySide6
- FastAPI
- SQLite
- Twitch EventSub
- OBS WebSocket

## Development

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Start the backend:

```powershell
python -m uvicorn gothic_twitch.api.main:app --app-dir src --reload
```

API documentation:

http://127.0.0.1:8000/docs
