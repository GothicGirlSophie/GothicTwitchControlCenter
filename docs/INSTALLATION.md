# Installation

This guide describes the current local development setup for Gothic Twitch Control Center on Windows.

## Requirements

- Windows 10 or Windows 11
- Python 3.13
- Git
- A Twitch Developer Application
- A working internet connection for Twitch OAuth

## 1. Clone the repository

```powershell
git clone https://github.com/GothicGirlSophie/GothicTwitchControlCenter.git
cd GothicTwitchControlCenter
```

## 2. Create and activate a virtual environment

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, review your local PowerShell execution-policy settings. Do not change system-wide policy unnecessarily.

## 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Configure Twitch OAuth

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set your Twitch Client ID:

```dotenv
TWITCH_CLIENT_ID=YOUR_TWITCH_CLIENT_ID
TWITCH_REDIRECT_URI=http://127.0.0.1:8000/auth/twitch/callback
```

In the Twitch Developer Console, configure the same redirect URL:
`http://127.0.0.1:8000/auth/twitch/callback`

Keep `.env` private. Never commit it, publish it, or share access/refresh tokens.

## 5. Start the backend

Open a PowerShell terminal in the repository root:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m uvicorn gothic_twitch.api.main:app --reload
```

The local API is available at `http://127.0.0.1:8000`.

## 6. Start the desktop application

Open a second PowerShell terminal in the repository root, activate `.venv`, and run:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m gothic_twitch.desktop.run
```

The backend and desktop application currently run as separate processes.

## 7. Connect Twitch

In the desktop dashboard, choose **CONNECT TWITCH**. The browser opens the Twitch authorization page. After granting access, Twitch redirects to the local callback page.

The dashboard polls the backend for account status.

## Troubleshooting

- **Backend offline:** confirm Uvicorn is running in the first terminal.
- **Twitch redirect error:** the redirect URL in the Twitch Developer Console and `.env` must match exactly.
- **Missing Client ID:** check `.env`; do not put credentials in source code.
- **Python import errors:** confirm the virtual environment is active and `PYTHONPATH` points to the repository's `src` directory.
