# 🖤 Gothic Twitch Control Center

**An all-in-one streaming control center for Twitch creators.**

Gothic Twitch Control Center is an ambitious desktop and web application designed to bring your entire streaming workflow into one centralized platform.

Manage Twitch, OBS Studio, stream overlays, alerts, chat and Discord notifications through one unified interface.

> Status: Early Development — Alpha

## ✨ Planned Features

- **Dashboard** – Central overview of your streaming environment.
- **Twitch Manager** – Account integration, stream title, category and tags.
- **OBS Manager** – Control OBS scenes, sources and streaming operations.
- **Overlay Manager** – Create and manage custom browser overlays.
- **Alert Manager** – Follower, subscription, raid and other event alerts.
- **Notification Center** – Centralized streaming event notifications.
- **Chat Manager** – Twitch chat and moderation tools.
- **Stream Scheduler** – Manage upcoming streams.
- **Discord Integration** – Automated go-live notifications.
- **Desktop & Web** – Unified control through desktop and browser interfaces.

*Features are planned and will be implemented progressively.*

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13 | Core application |
| PySide6 | Desktop application |
| FastAPI | Backend API |
| SQLite | Local database |
| Twitch API | Twitch integration |
| Twitch EventSub | Real-time events |
| OBS WebSocket | OBS integration |
| HTML / CSS / JavaScript | Web interface and overlays |
| Pytest | Automated testing |

## 🚀 Getting Started

### Requirements

- Windows 10 / 11
- Python 3.13
- Git

### Installation

Clone the repository:

```powershell
git clone https://github.com/GothicGirlSophie/GothicTwitchControlCenter.git

cd GothicTwitchControlCenter
```

Create a virtual environment:

```powershell
py -3.13 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install --upgrade pip

pip install -r requirements.txt
```

### Start the Desktop Application

```powershell
$env:PYTHONPATH = "$PWD\src"

python -m gothic_twitch.desktop.run
```

### Start the Backend API

```powershell
$env:PYTHONPATH = "$PWD\src"

python -m uvicorn gothic_twitch.api.main:app --reload
```

API documentation:

http://127.0.0.1:8000/docs

Health check:

http://127.0.0.1:8000/health

## 📁 Project Structure

```text
GothicTwitchControlCenter/
├── src/
│   └── gothic_twitch/
│       ├── core/
│       ├── api/
│       ├── twitch/
│       ├── obs/
│       ├── notifications/
│       ├── overlays/
│       ├── chat/
│       ├── integrations/
│       ├── database/
│       ├── desktop/
│       └── web/
├── frontend/
├── assets/
├── config/
├── tests/
├── scripts/
├── docs/
├── requirements.txt
└── README.md
```

## 🎨 Design

The application follows a custom Gothic-inspired visual identity:

- Deep black backgrounds
- Dark violet primary accents
- Blood-red highlights
- Modern typography
- Clean and modular interface

## 🗺️ Roadmap

- [x] Initial project setup
- [x] FastAPI backend foundation
- [x] PySide6 desktop foundation
- [x] Gothic desktop dashboard
- [x] Functional navigation
- [ ] Twitch OAuth integration
- [ ] Twitch API integration
- [ ] OBS WebSocket integration
- [ ] Overlay and alert system
- [ ] Discord notifications
- [ ] Web dashboard
- [ ] First beta release
- [ ] Version 1.0 release

## 🔐 Security

Never commit private credentials, Twitch access tokens, client secrets or Discord webhooks.

Use environment variables and secure credential storage for sensitive configuration.

## 👩‍💻 Author

**GothicGirlSophie**

Independent software project focused on creating a unified streaming management experience.

GitHub: https://github.com/GothicGirlSophie

Twitch: https://www.twitch.tv/gothicgirlsophie


## 📜 License

This project is licensed under the MIT License.

Copyright (c) 2026 GothicGirlSophie

See the [LICENSE](LICENSE) file for details.

---

**Built with 🖤 by GothicGirlSophie.**