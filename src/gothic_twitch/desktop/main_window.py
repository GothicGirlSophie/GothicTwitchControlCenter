
import sys
import time
import httpx
import keyring
import obsws_python

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QGridLayout,
    QStackedWidget,
    QMessageBox,
    QScrollArea,
    QLineEdit,
    QComboBox,
)


API_BASE_URL = "http://127.0.0.1:8000"


STYLE = """
QMainWindow, QWidget {
    background-color: #0b0910;
    color: #eee8f5;
    font-family: "Segoe UI";
    font-size: 10pt;
}

QLabel {
    background-color: transparent;
    border: none;
}

QFrame#Sidebar {
    background-color: #100d18;
    border-right: 1px solid #302039;
}

QLabel#Logo {
    color: #d3a7ff;
    font-size: 19pt;
    font-weight: bold;
}

QLabel#Subtitle {
    color: #8f829d;
    font-size: 8pt;
}

QLabel#PageTitle {
    color: #f5edff;
    font-size: 23pt;
    font-weight: bold;
}

QFrame#Topbar {
    background-color: #100d18;
    border-bottom: 1px solid #302039;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #b7a9c5;
    border: none;
    border-radius: 7px;
    padding: 12px;
    text-align: left;
}

QPushButton#NavButton:hover {
    background-color: #21172d;
    color: #ffffff;
}

QPushButton#NavButton:checked {
    background-color: #30203f;
    color: #d9b5ff;
    border-left: 3px solid #bd75f5;
}

QFrame#Panel {
    background-color: #15111e;
    border: 1px solid #30233b;
    border-radius: 12px;
}

QLabel#CardTitle {
    color: #a99bb8;
    font-size: 9pt;
}

QLabel#CardValue {
    color: #f2e7ff;
    font-size: 23pt;
    font-weight: bold;
}

QLabel#Muted {
    color: #8e819b;
}

QLabel#AccountName {
    color: #d9b5ff;
    font-size: 14pt;
    font-weight: bold;
}

QPushButton#ActionButton {
    background-color: #51276c;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 11px 18px;
    font-weight: bold;
}

QPushButton#ActionButton:hover {
    background-color: #713994;
}

QPushButton#SecondaryButton {
    background-color: #21182b;
    color: #d8c5e8;
    border: 1px solid #483454;
    border-radius: 8px;
    padding: 11px 18px;
}

QPushButton#SecondaryButton:hover {
    background-color: #30213d;
}
"""



class StatusWorker(QThread):
    """Fetch Twitch connection status without blocking the UI."""

    status_received = Signal(dict)
    request_failed = Signal(str)

    def run(self):
        try:
            response = httpx.get(
                f"{API_BASE_URL}/auth/twitch/status",
                timeout=3.0,
            )
            response.raise_for_status()
            self.status_received.emit(response.json())

        except httpx.HTTPError:
            self.request_failed.emit(
                "Backend nicht erreichbar"
            )



class AvatarWorker(QThread):
    """Download a Twitch profile image without blocking the UI."""

    image_received = Signal(bytes)
    download_failed = Signal(str)

    def __init__(self, image_url):
        super().__init__()
        self.image_url = image_url

    def run(self):
        try:
            response = httpx.get(
                self.image_url,
                timeout=10.0,
                follow_redirects=True,
                headers={"User-Agent": "GothicTwitchControlCenter/1.0"},
            )
            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if not content_type.startswith("image/"):
                raise ValueError("Twitch lieferte keine Bilddatei.")

            self.image_received.emit(response.content)

        except (httpx.HTTPError, ValueError) as exc:
            self.download_failed.emit(str(exc))



class DisconnectWorker(QThread):
    """Disconnect a Twitch account without blocking the UI."""

    finished_result = Signal(bool, str)

    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id

    def run(self):
        try:
            response = httpx.delete(
                f"{API_BASE_URL}/auth/twitch/accounts/{self.user_id}",
                timeout=5.0,
            )

            response.raise_for_status()

            self.finished_result.emit(
                True,
                "Twitch-Account wurde lokal getrennt."
            )

        except httpx.HTTPStatusError as exc:
            self.finished_result.emit(
                False,
                f"Backend-Fehler: HTTP {exc.response.status_code}"
            )

        except httpx.HTTPError:
            self.finished_result.emit(
                False,
                "Backend nicht erreichbar."
            )




class TwitchChannelWorker(QThread):
    """Load channel information and live status in the background."""

    result_received = Signal(dict, dict)
    request_failed = Signal(str)

    def __init__(self, user_id):
        super().__init__()
        self.user_id = str(user_id)

    def run(self):
        try:
            channel_response = httpx.get(
                f"{API_BASE_URL}/twitch/channel",
                params={"user_id": self.user_id},
                timeout=15.0,
            )
            channel_response.raise_for_status()
            stream_response = httpx.get(
                f"{API_BASE_URL}/twitch/stream",
                params={"user_id": self.user_id},
                timeout=15.0,
            )
            stream_response.raise_for_status()
            channel = channel_response.json().get("channel", {})
            stream_data = stream_response.json()
            self.result_received.emit(channel, stream_data)
        except httpx.HTTPStatusError as exc:
            self.request_failed.emit(
                f"Twitch API Fehler: HTTP {exc.response.status_code}"
            )
        except httpx.HTTPError:
            self.request_failed.emit("Backend oder Twitch API nicht erreichbar.")
        except (ValueError, TypeError):
            self.request_failed.emit("Ungültige Antwort vom Backend.")


class TwitchCategorySearchWorker(QThread):
    """Search Twitch categories through the local backend."""

    result_received = Signal(list)
    request_failed = Signal(str)

    def __init__(self, user_id, query):
        super().__init__()
        self.user_id = str(user_id)
        self.query = query

    def run(self):
        try:
            response = httpx.get(
                f"{API_BASE_URL}/twitch/categories",
                params={"user_id": self.user_id, "query": self.query},
                timeout=15.0,
            )
            response.raise_for_status()
            self.result_received.emit(response.json().get("categories", []))
        except httpx.HTTPStatusError as exc:
            self.request_failed.emit(
                f"Kategoriesuche fehlgeschlagen: HTTP {exc.response.status_code}"
            )
        except httpx.HTTPError:
            self.request_failed.emit("Backend oder Twitch API nicht erreichbar.")


class TwitchChannelUpdateWorker(QThread):
    """Update Twitch channel metadata in the background."""

    update_finished = Signal(bool, str)
    request_failed = Signal(str)

    def __init__(self, user_id, payload):
        super().__init__()
        self.user_id = str(user_id)
        self.payload = payload

    def run(self):
        try:
            response = httpx.patch(
                f"{API_BASE_URL}/twitch/channel",
                params={"user_id": self.user_id},
                json=self.payload,
                timeout=20.0,
            )
            response.raise_for_status()
            self.update_finished.emit(
                True, "Deine Twitch-Kanalinformationen wurden aktualisiert."
            )
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get("detail", "")
            except ValueError:
                detail = ""
            self.update_finished.emit(
                False,
                detail or f"Twitch API Fehler: HTTP {exc.response.status_code}",
            )
        except httpx.HTTPError:
            self.update_finished.emit(
                False, "Backend oder Twitch API nicht erreichbar."
            )


class OBSWorker(QThread):
    """Run OBS WebSocket requests outside the Qt UI thread."""

    result_received = Signal(dict)
    request_failed = Signal(str)

    def __init__(self, operation, host, port, password, scene_name=None):
        super().__init__()
        self.operation = operation
        self.host = host
        self.port = int(port)
        self.password = password
        self.scene_name = scene_name

    @staticmethod
    def _value(obj, *names, default=None):
        for name in names:
            if isinstance(obj, dict) and name in obj:
                return obj[name]
            if hasattr(obj, name):
                return getattr(obj, name)
        return default

    def run(self):
        client = None
        try:
            client = obsws_python.ReqClient(
                host=self.host,
                port=self.port,
                password=self.password,
                timeout=5,
            )

            version = client.get_version()
            result = {
                "operation": self.operation,
                "obs_version": self._value(version, "obs_version", default="OBS Studio"),
                "websocket_version": self._value(version, "obs_web_socket_version", default=""),
            }

            if self.operation in {"connect", "refresh", "status"}:
                scene_data = client.get_scene_list()
                result["scenes"] = [
                    item.get("sceneName", "")
                    for item in getattr(scene_data, "scenes", [])
                    if item.get("sceneName")
                ]
                result["current_scene"] = getattr(
                    scene_data, "current_program_scene_name", ""
                )

            elif self.operation == "switch_scene":
                client.set_current_program_scene(self.scene_name)
                result["current_scene"] = self.scene_name

            elif self.operation == "start_stream":
                client.start_stream()

            elif self.operation == "stop_stream":
                client.stop_stream()

            elif self.operation == "start_record":
                client.start_record()

            elif self.operation == "stop_record":
                client.stop_record()

            if self.operation in {"connect", "refresh", "status", "start_stream", "stop_stream", "start_record", "stop_record"}:
                stream = client.get_stream_status()
                record = client.get_record_status()
                stats = client.get_stats()
                result["stream_active"] = bool(self._value(stream, "output_active", default=False))
                result["stream_reconnecting"] = bool(self._value(stream, "output_reconnecting", default=False))
                result["stream_bytes"] = int(self._value(stream, "output_bytes", default=0) or 0)
                result["stream_timecode"] = self._value(stream, "output_timecode", default="00:00:00")
                result["record_active"] = bool(self._value(record, "output_active", default=False))
                result["record_timecode"] = self._value(record, "output_timecode", default="00:00:00")
                result["fps"] = float(self._value(stats, "active_fps", default=0.0) or 0.0)
                result["cpu_usage"] = float(self._value(stats, "cpu_usage", default=0.0) or 0.0)
                result["render_skipped_frames"] = int(self._value(stats, "render_skipped_frames", default=0) or 0)
                result["output_skipped_frames"] = int(self._value(stats, "output_skipped_frames", default=0) or 0)

            self.result_received.emit(result)

        except Exception as exc:
            self.request_failed.emit(
                f"OBS-Anfrage fehlgeschlagen: {type(exc).__name__}: {exc}"
            )
        finally:
            if client is not None:
                try:
                    client.disconnect()
                except Exception:
                    pass


class StatusCard(QFrame):

    def __init__(self, title, value, description):
        super().__init__()

        self.setObjectName("Panel")
        self.setMinimumHeight(125)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)

        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")

        self.value_label = QLabel(value)
        self.value_label.setObjectName("CardValue")

        self.description_label = QLabel(description)
        self.description_label.setObjectName("Muted")

        layout.addWidget(title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.description_label)
        layout.addStretch()

    def set_value(self, value, description=None):
        self.value_label.setText(value)

        if description is not None:
            self.description_label.setText(description)


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Gothic Twitch Control Center")
        self.resize(1450, 900)
        self.setMinimumSize(1100, 700)

        self.setStyleSheet(STYLE)

        self.nav_buttons = []
        self.pages = {}

        self.status_worker = None
        self.disconnect_worker = None
        self.twitch_accounts = []
        self.avatar_workers = []
        self.channel_worker = None
        self.category_worker = None
        self.channel_update_worker = None
        self.selected_twitch_user_id = None
        self.obs_worker = None
        self.obs_current_operation = None
        self.obs_connected = False
        self.obs_stream_active = False
        self.obs_record_active = False
        self.obs_version_text = ""
        self.obs_previous_bytes = None
        self.obs_previous_sample_time = None
        self.obs_bitrate_kbps = 0.0
        self.obs_previous_render_dropped = None
        self.obs_previous_output_dropped = None

        self.setup_ui()

        # Refresh account status every 5 seconds.
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(
            self.refresh_twitch_status
        )
        self.status_timer.start(5000)

        # Refresh stream and channel data every 30 seconds.
        self.stream_refresh_timer = QTimer(self)
        self.stream_refresh_timer.timeout.connect(self.refresh_stream_data)
        self.stream_refresh_timer.start(30000)

        self.obs_metrics_timer = QTimer(self)
        self.obs_metrics_timer.timeout.connect(self.refresh_obs_metrics)
        self.obs_metrics_timer.start(2000)

        self.refresh_twitch_status()

    def setup_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self.create_sidebar())

        main_area = QWidget()
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        main_layout.addWidget(self.create_topbar())

        self.stack = QStackedWidget()

        self.create_pages()

        main_layout.addWidget(self.stack)

        root.addWidget(main_area, 1)

    def create_sidebar(self):

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(245)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(15, 25, 15, 20)
        layout.setSpacing(8)

        logo = QLabel("GOTHIC")
        logo.setObjectName("Logo")

        subtitle = QLabel("TWITCH CONTROL CENTER")
        subtitle.setObjectName("Subtitle")

        layout.addWidget(logo)
        layout.addWidget(subtitle)
        layout.addSpacing(30)

        navigation = [
            ("⌂", "Dashboard"),
            ("◉", "Twitch Manager"),
            ("▣", "OBS Manager"),
            ("◇", "Overlay Manager"),
            ("♢", "Alert Manager"),
            ("✉", "Notifications"),
            ("☰", "Chat Manager"),
            ("◷", "Stream Scheduler"),
            ("⚙", "Settings"),
        ]

        for icon, name in navigation:

            button = QPushButton(f"{icon}   {name}")
            button.setObjectName("NavButton")
            button.setCheckable(True)

            button.clicked.connect(
                lambda checked=False, page=name:
                self.navigate(page)
            )

            self.nav_buttons.append(button)
            layout.addWidget(button)

        layout.addStretch()

        version = QLabel("VERSION 1.0.0-ALPHA.3")
        version.setObjectName("Subtitle")

        layout.addWidget(version)

        return sidebar

    def create_topbar(self):

        topbar = QFrame()
        topbar.setObjectName("Topbar")
        topbar.setFixedHeight(65)

        layout = QHBoxLayout(topbar)
        layout.setContentsMargins(25, 10, 25, 10)

        title = QLabel("CONTROL CENTER")
        title.setStyleSheet(
            "font-weight: bold; color: #d5b5ed;"
        )

        layout.addWidget(title)
        layout.addStretch()

        self.backend_status_label = QLabel(
            "● CHECKING BACKEND..."
        )
        self.backend_status_label.setStyleSheet(
            "color: #d6b66e;"
        )

        profile = QLabel("GothicGirlSophie")
        profile.setStyleSheet("color: #c6b5d3;")

        layout.addWidget(self.backend_status_label)
        layout.addSpacing(25)
        layout.addWidget(profile)

        return topbar

    def create_pages(self):

        modules = [
            "Dashboard",
            "Twitch Manager",
            "OBS Manager",
            "Overlay Manager",
            "Alert Manager",
            "Notifications",
            "Chat Manager",
            "Stream Scheduler",
            "Settings",
        ]

        for module in modules:

            if module == "Dashboard":
                page = self.create_dashboard()

            elif module == "Twitch Manager":
                page = self.create_twitch_manager()

            elif module == "OBS Manager":
                page = self.create_obs_manager()

            else:
                page = self.create_module_page(module)

            self.pages[module] = page
            self.stack.addWidget(page)

        self.navigate("Dashboard")

    def navigate(self, page_name):

        if page_name not in self.pages:
            return

        self.stack.setCurrentWidget(self.pages[page_name])

        for button in self.nav_buttons:
            button.setChecked(
                page_name in button.text()
            )

    def create_twitch_manager(self):

        page = QWidget()

        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 25, 30, 25)
        layout.setSpacing(20)

        heading = QLabel("Twitch Manager")
        heading.setObjectName("PageTitle")

        description = QLabel(
            "Verwalte deine verbundenen Twitch-Accounts."
        )
        description.setObjectName("Muted")

        layout.addWidget(heading)
        layout.addWidget(description)

        overview = QFrame()
        overview.setObjectName("Panel")

        overview_layout = QVBoxLayout(overview)
        overview_layout.setContentsMargins(20, 18, 20, 18)

        self.account_count_label = QLabel(
            "VERBUNDENE ACCOUNTS: 0"
        )
        self.account_count_label.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )
        overview_layout.addWidget(self.account_count_label)

        layout.addWidget(overview)

        account_panel = QFrame()
        account_panel.setObjectName("Panel")

        account_panel_layout = QVBoxLayout(account_panel)
        account_panel_layout.setContentsMargins(20, 20, 20, 20)

        account_title = QLabel("DEINE TWITCH ACCOUNTS")
        account_title.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )
        account_panel_layout.addWidget(account_title)

        self.account_scroll = QScrollArea()
        self.account_scroll.setWidgetResizable(True)
        self.account_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.account_list_widget = QWidget()
        self.account_list_layout = QVBoxLayout(self.account_list_widget)
        self.account_list_layout.setContentsMargins(0, 10, 0, 0)
        self.account_list_layout.setSpacing(12)

        self.account_scroll.setWidget(self.account_list_widget)
        account_panel_layout.addWidget(self.account_scroll, 1)

        layout.addWidget(account_panel, 1)

        # Twitch Stream Manager
        stream_panel = QFrame()
        stream_panel.setObjectName("Panel")
        stream_layout = QVBoxLayout(stream_panel)
        stream_layout.setContentsMargins(20, 18, 20, 18)
        stream_layout.setSpacing(12)

        stream_heading = QLabel("TWITCH STREAM MANAGER")
        stream_heading.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )
        stream_layout.addWidget(stream_heading)

        self.stream_status_label = QLabel("● STATUS WIRD GELADEN")
        self.stream_status_label.setStyleSheet(
            "color: #d6b66e; font-weight: bold;"
        )
        stream_layout.addWidget(self.stream_status_label)

        self.stream_current_title_label = QLabel("Titel: Noch nicht geladen")
        self.stream_current_title_label.setObjectName("Muted")
        self.stream_current_title_label.setWordWrap(True)
        stream_layout.addWidget(self.stream_current_title_label)

        self.stream_current_category_label = QLabel("Kategorie: Noch nicht geladen")
        self.stream_current_category_label.setObjectName("Muted")
        stream_layout.addWidget(self.stream_current_category_label)

        self.stream_last_updated_label = QLabel("Letzte Aktualisierung: Noch nicht erfolgt")
        self.stream_last_updated_label.setObjectName("Muted")
        stream_layout.addWidget(self.stream_last_updated_label)

        title_caption = QLabel("NEUER STREAMTITEL")
        title_caption.setObjectName("CardTitle")
        stream_layout.addWidget(title_caption)

        self.stream_title_input = QLineEdit()
        self.stream_title_input.setPlaceholderText(
            "Neuen Twitch-Streamtitel eingeben (max. 140 Zeichen)"
        )
        self.stream_title_input.setMaxLength(140)
        self.stream_title_input.setMinimumHeight(40)
        stream_layout.addWidget(self.stream_title_input)

        category_caption = QLabel("TWITCH-KATEGORIE SUCHEN")
        category_caption.setObjectName("CardTitle")
        stream_layout.addWidget(category_caption)

        category_row = QHBoxLayout()
        self.category_search_input = QLineEdit()
        self.category_search_input.setPlaceholderText(
            "Zum Beispiel: Just Chatting, Minecraft, Tetris Effect"
        )
        self.category_search_input.setMinimumHeight(40)

        self.category_search_button = QPushButton("SEARCH")
        self.category_search_button.setObjectName("SecondaryButton")
        self.category_search_button.clicked.connect(self.search_twitch_categories)

        category_row.addWidget(self.category_search_input, 1)
        category_row.addWidget(self.category_search_button)
        stream_layout.addLayout(category_row)

        self.category_combo = QComboBox()
        self.category_combo.setMinimumHeight(40)
        self.category_combo.setPlaceholderText("Kategorie auswählen")
        stream_layout.addWidget(self.category_combo)

        stream_actions = QHBoxLayout()
        self.refresh_stream_button = QPushButton("REFRESH STREAM DATA")
        self.refresh_stream_button.setObjectName("SecondaryButton")
        self.refresh_stream_button.clicked.connect(self.refresh_stream_data)

        self.save_title_button = QPushButton("SAVE TITLE")
        self.save_title_button.setObjectName("ActionButton")
        self.save_title_button.clicked.connect(self.save_stream_title)

        self.save_category_button = QPushButton("SAVE CATEGORY")
        self.save_category_button.setObjectName("ActionButton")
        self.save_category_button.clicked.connect(self.save_stream_category)

        stream_actions.addWidget(self.refresh_stream_button)
        stream_actions.addStretch()
        stream_actions.addWidget(self.save_title_button)
        stream_actions.addWidget(self.save_category_button)
        stream_layout.addLayout(stream_actions)

        layout.addWidget(stream_panel)

        actions = QHBoxLayout()

        refresh_button = QPushButton("REFRESH ACCOUNTS")
        refresh_button.setObjectName("SecondaryButton")
        refresh_button.clicked.connect(self.refresh_twitch_status)

        connect_button = QPushButton("ADD TWITCH ACCOUNT")
        connect_button.setObjectName("ActionButton")
        connect_button.clicked.connect(self.connect_twitch)

        actions.addWidget(refresh_button)
        actions.addWidget(connect_button)
        actions.addStretch()

        layout.addLayout(actions)

        self.render_twitch_accounts()
        return page

    def refresh_stream_data(self):
        if not self.twitch_accounts:
            self.stream_status_label.setText("● KEIN TWITCH-ACCOUNT VERBUNDEN")
            self.stream_status_label.setStyleSheet(
                "color: #d6b66e; font-weight: bold;"
            )
            return

        account = self.twitch_accounts[0]
        user_id = str(account.get("user_id", ""))
        if not user_id:
            return

        if self.channel_worker is not None and self.channel_worker.isRunning():
            return

        self.selected_twitch_user_id = user_id
        self.stream_status_label.setText("● STREAMDATEN WERDEN GELADEN")
        self.stream_status_label.setStyleSheet(
            "color: #d6b66e; font-weight: bold;"
        )

        self.channel_worker = TwitchChannelWorker(user_id)
        self.channel_worker.result_received.connect(self.update_stream_data)
        self.channel_worker.request_failed.connect(self.handle_stream_error)
        self.channel_worker.finished.connect(self.channel_worker_finished)
        self.channel_worker.start()

    def channel_worker_finished(self):
        worker = self.channel_worker
        if worker is not None:
            worker.deleteLater()
        self.channel_worker = None

    def update_stream_data(self, channel, stream_data):
        self.stream_last_updated_label.setText(
            "Letzte Aktualisierung: "
            + datetime.now().strftime("%d.%m.%Y um %H:%M:%S")
        )
        is_live = bool(stream_data.get("is_live"))
        if is_live:
            stream = stream_data.get("stream") or {}
            self.stream_status_label.setText(
                f"● LIVE – {stream.get('viewer_count', 0)} VIEWER"
            )
            self.stream_status_label.setStyleSheet(
                "color: #80d6a0; font-weight: bold;"
            )
        else:
            self.stream_status_label.setText("● OFFLINE")
            self.stream_status_label.setStyleSheet(
                "color: #d6b66e; font-weight: bold;"
            )

        current_title = channel.get("title", "")
        current_category = channel.get("game_name", "")
        self.stream_current_title_label.setText(
            f"Aktueller Titel: {current_title or 'Nicht gesetzt'}"
        )
        self.stream_current_category_label.setText(
            f"Aktuelle Kategorie: {current_category or 'Nicht gesetzt'}"
        )

        if not self.stream_title_input.hasFocus():
            self.stream_title_input.setText(current_title)

        current_game_id = str(channel.get("game_id", ""))
        if current_game_id:
            existing_index = self.category_combo.findData(current_game_id)
            if existing_index < 0:
                self.category_combo.insertItem(
                    0,
                    current_category or "Aktuelle Kategorie",
                    current_game_id,
                )
                self.category_combo.setCurrentIndex(0)

    def handle_stream_error(self, message):
        self.stream_status_label.setText("● STREAMDATEN NICHT VERFÜGBAR")
        self.stream_status_label.setStyleSheet(
            "color: #e27d7d; font-weight: bold;"
        )
        self.stream_current_title_label.setText(message)

    def search_twitch_categories(self):
        query = self.category_search_input.text().strip()
        if not query:
            QMessageBox.information(
                self, "Kategoriesuche", "Bitte gib einen Suchbegriff ein."
            )
            return

        if not self.twitch_accounts:
            QMessageBox.warning(
                self, "Twitch Manager", "Verbinde zuerst einen Twitch-Account."
            )
            return

        if self.category_worker is not None and self.category_worker.isRunning():
            return

        user_id = str(self.twitch_accounts[0].get("user_id", ""))
        self.category_search_button.setEnabled(False)
        self.category_search_button.setText("SEARCHING...")

        self.category_worker = TwitchCategorySearchWorker(user_id, query)
        self.category_worker.result_received.connect(
            self.update_category_results
        )
        self.category_worker.request_failed.connect(
            self.handle_category_search_error
        )
        self.category_worker.finished.connect(
            self.category_worker_finished
        )
        self.category_worker.start()

    def category_worker_finished(self):
        worker = self.category_worker
        if worker is not None:
            worker.deleteLater()
        self.category_worker = None
        self.category_search_button.setEnabled(True)
        self.category_search_button.setText("SEARCH")

    def update_category_results(self, categories):
        self.category_combo.clear()
        if not categories:
            QMessageBox.information(
                self, "Kategoriesuche", "Keine passenden Twitch-Kategorien gefunden."
            )
            return

        for category in categories:
            name = category.get("name", "Unbekannte Kategorie")
            category_id = str(category.get("id", ""))
            if category_id:
                self.category_combo.addItem(name, category_id)

        if self.category_combo.count() == 0:
            QMessageBox.information(
                self, "Kategoriesuche", "Twitch lieferte keine gültigen Kategorien."
            )

    def handle_category_search_error(self, message):
        QMessageBox.warning(self, "Kategoriesuche", message)

    def save_stream_title(self):
        new_title = self.stream_title_input.text().strip()
        if not new_title:
            QMessageBox.information(
                self, "Twitch Stream Manager",
                "Bitte gib zuerst einen Streamtitel ein."
            )
            return
        self.save_stream_field({"title": new_title}, "title")

    def save_stream_category(self):
        selected_game_id = self.category_combo.currentData()
        if not selected_game_id:
            QMessageBox.information(
                self, "Twitch Stream Manager",
                "Bitte suche zuerst eine Kategorie und wähle sie aus."
            )
            return
        self.save_stream_field(
            {"game_id": str(selected_game_id)}, "category"
        )

    def save_stream_field(self, payload, field_name):
        if not self.twitch_accounts:
            QMessageBox.warning(
                self, "Twitch Manager", "Verbinde zuerst einen Twitch-Account."
            )
            return

        if (
            self.channel_update_worker is not None
            and self.channel_update_worker.isRunning()
        ):
            return

        user_id = str(self.twitch_accounts[0].get("user_id", ""))
        field_label = "Streamtitel" if field_name == "title" else "Kategorie"
        confirmation = QMessageBox.question(
            self,
            f"{field_label} aktualisieren",
            f"Möchtest du den {field_label} wirklich auf Twitch ändern?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        self.save_title_button.setEnabled(False)
        self.save_category_button.setEnabled(False)
        if field_name == "title":
            self.save_title_button.setText("SAVING...")
        else:
            self.save_category_button.setText("SAVING...")

        self.channel_update_worker = TwitchChannelUpdateWorker(
            user_id, payload
        )
        self.channel_update_worker.update_finished.connect(
            self.handle_stream_update_result
        )
        self.channel_update_worker.finished.connect(
            self.channel_update_worker_finished
        )
        self.channel_update_worker.start()

    def handle_stream_update_result(self, success, message):
        if success:
            self.stream_status_label.setText("● ÄNDERUNG ERFOLGREICH GESPEICHERT")
            self.stream_status_label.setStyleSheet(
                "color: #80d6a0; font-weight: bold;"
            )
            QMessageBox.information(self, "Twitch Stream Manager", message)
            self.refresh_stream_data()
        else:
            self.stream_status_label.setText("● ÄNDERUNG FEHLGESCHLAGEN")
            self.stream_status_label.setStyleSheet(
                "color: #e27d7d; font-weight: bold;"
            )
            QMessageBox.warning(self, "Twitch Stream Manager", message)

    def channel_update_worker_finished(self):
        worker = self.channel_update_worker
        if worker is not None:
            worker.deleteLater()
        self.channel_update_worker = None
        self.save_title_button.setEnabled(True)
        self.save_category_button.setEnabled(True)
        self.save_title_button.setText("SAVE TITLE")
        self.save_category_button.setText("SAVE CATEGORY")

    def render_twitch_accounts(self):

        if not hasattr(self, "account_list_layout"):
            return

        while self.account_list_layout.count():
            item = self.account_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        accounts = getattr(self, "twitch_accounts", [])

        self.account_count_label.setText(
            f"VERBUNDENE ACCOUNTS: {len(accounts)}"
        )

        if not accounts:
            empty_label = QLabel(
                "Noch keine Twitch-Accounts verbunden."
            )
            empty_label.setObjectName("Muted")
            self.account_list_layout.addWidget(empty_label)
            self.account_list_layout.addStretch()
            return

        for account in accounts:
            user_id = str(account.get("user_id", ""))
            display_name = account.get(
                "display_name",
                account.get("login", "Twitch Account"),
            )
            login = account.get("login", "unknown")

            card = QFrame()
            card.setObjectName("Panel")

            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(18, 15, 18, 15)
            card_layout.setSpacing(16)

            avatar_label = QLabel("G")
            avatar_label.setFixedSize(64, 64)
            avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            avatar_label.setStyleSheet(
                "background-color: #30203f;"
                "color: #e8cfff;"
                "border: 1px solid #68477f;"
                "border-radius: 32px;"
                "font-size: 22pt;"
                "font-weight: bold;"
            )

            information = QVBoxLayout()
            information.setSpacing(4)

            name_label = QLabel(display_name)
            name_label.setObjectName("AccountName")

            login_label = QLabel(f"@{login}")
            login_label.setObjectName("Muted")

            id_label = QLabel(f"User ID: {user_id}")
            id_label.setObjectName("Muted")

            connected_at = account.get("connected_at")
            if connected_at:
                from datetime import datetime
                connected_text = datetime.fromtimestamp(
                    connected_at
                ).strftime("%d.%m.%Y um %H:%M")
            else:
                connected_text = "Verbindungszeitpunkt nicht verfügbar"

            connected_label = QLabel(
                f"Verbunden seit: {connected_text}"
            )
            connected_label.setObjectName("Muted")

            status_label = QLabel("● CONNECTED")
            status_label.setStyleSheet(
                "color: #80d6a0; font-weight: bold;"
            )

            # Token status is based on the expiry timestamp supplied by the backend.
            expires_at = account.get("expires_at")
            last_refreshed_at = account.get("last_refreshed_at")

            if expires_at:
                try:
                    remaining_seconds = int(expires_at) - int(time.time())
                except (TypeError, ValueError):
                    remaining_seconds = None

                if remaining_seconds is None:
                    token_text = "● TOKENSTATUS UNBEKANNT"
                    token_color = "#d6b66e"
                    expiry_text = "Ablaufzeitpunkt ist ungültig"
                elif remaining_seconds <= 0:
                    token_text = "● TOKEN ABGELAUFEN"
                    token_color = "#e27d7d"
                    expiry_text = "Erneute Anmeldung möglicherweise erforderlich"
                elif remaining_seconds <= 300:
                    token_text = "● REFRESH FÄLLIG"
                    token_color = "#d6b66e"
                    expiry_text = "Token läuft innerhalb der nächsten 5 Minuten ab"
                else:
                    token_text = "● TOKEN GÜLTIG"
                    token_color = "#80d6a0"
                    expiry_text = (
                        "Token läuft ab: "
                        f"{datetime.fromtimestamp(int(expires_at)).strftime('%d.%m.%Y um %H:%M')}"
                    )
            else:
                token_text = "● TOKENSTATUS UNBEKANNT"
                token_color = "#d6b66e"
                expiry_text = "Ablaufzeitpunkt nicht verfügbar"

            token_status_label = QLabel(token_text)
            token_status_label.setStyleSheet(
                f"color: {token_color}; font-weight: bold;"
            )

            token_expiry_label = QLabel(expiry_text)
            token_expiry_label.setObjectName("Muted")

            if last_refreshed_at:
                try:
                    refresh_text = (
                        "Letzter Refresh: "
                        f"{datetime.fromtimestamp(int(last_refreshed_at)).strftime('%d.%m.%Y um %H:%M:%S')}"
                    )
                except (TypeError, ValueError, OSError):
                    refresh_text = "Letzter Refresh: Zeitstempel ungültig"
            else:
                refresh_text = "Letzter Refresh: Noch nicht durchgeführt"

            last_refresh_label = QLabel(refresh_text)
            last_refresh_label.setObjectName("Muted")

            information.addWidget(name_label)
            information.addWidget(login_label)
            information.addWidget(id_label)
            information.addWidget(connected_label)
            information.addWidget(status_label)
            information.addWidget(token_status_label)
            information.addWidget(token_expiry_label)
            information.addWidget(last_refresh_label)

            card_layout.addWidget(avatar_label)
            image_url = account.get("profile_image_url")
            if image_url:
                worker = AvatarWorker(image_url)
                worker.image_received.connect(
                    lambda image_data, label=avatar_label:
                    self.handle_avatar_image(image_data, label)
                )
                worker.download_failed.connect(
                    lambda error, label=avatar_label:
                    label.setToolTip(
                        f"Profilbild konnte nicht geladen werden: {error}"
                    )
                )
                worker.finished.connect(
                    lambda current_worker=worker:
                    self.cleanup_avatar_worker(current_worker)
                )
                self.avatar_workers.append(worker)
                worker.start()

            disconnect_button = QPushButton("DISCONNECT")
            disconnect_button.setObjectName("SecondaryButton")
            disconnect_button.clicked.connect(
                lambda checked=False, uid=user_id:
                self.disconnect_twitch_account(uid)
            )

            card_layout.addLayout(information, 1)
            card_layout.addWidget(disconnect_button)

            self.account_list_layout.addWidget(card)

        self.account_list_layout.addStretch()

    def handle_avatar_image(self, image_data, avatar_label):

        pixmap = QPixmap()

        if pixmap.loadFromData(image_data):
            avatar_label.setPixmap(
                pixmap.scaled(
                    64,
                    64,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            avatar_label.setText("")

    def cleanup_avatar_worker(self, worker):

        if worker in self.avatar_workers:
            self.avatar_workers.remove(worker)

        worker.deleteLater()

    def disconnect_twitch_account(self, user_id):

        account = next(
            (
                item for item in self.twitch_accounts
                if str(item.get("user_id")) == str(user_id)
            ),
            None,
        )

        if account is None:
            return

        display_name = account.get(
            "display_name",
            account.get("login", "Twitch Account"),
        )

        confirmation = QMessageBox.question(
            self,
            "Twitch Account trennen",
            (
                f"Möchtest du {display_name} wirklich trennen?\\n\\n"
                "Die lokal gespeicherten Zugangsdaten werden gelöscht. "
                "Die Berechtigung bei Twitch wird dabei nicht widerrufen."
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        if self.disconnect_worker is not None:
            if self.disconnect_worker.isRunning():
                return

        self.disconnect_worker = DisconnectWorker(str(user_id))
        self.disconnect_worker.finished_result.connect(
            self.handle_disconnect_result
        )
        self.disconnect_worker.finished.connect(
            self.disconnect_worker_finished
        )
        self.disconnect_worker.start()

    def handle_disconnect_result(self, success, message):

        if success:
            QMessageBox.information(
                self,
                "Twitch Manager",
                message,
            )
            self.refresh_twitch_status()
        else:
            QMessageBox.warning(
                self,
                "Twitch Manager",
                message,
            )

    def disconnect_worker_finished(self):

        worker = self.disconnect_worker
        if worker is not None:
            worker.deleteLater()
        self.disconnect_worker = None

    def create_obs_manager(self):
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        page_layout.addWidget(scroll_area)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(30, 25, 30, 25)
        layout.setSpacing(18)
        scroll_area.setWidget(content)

        heading = QLabel("OBS Manager")
        heading.setObjectName("PageTitle")
        description = QLabel(
            "Verbinde OBS Studio über die lokale OBS-WebSocket-Schnittstelle."
        )
        description.setObjectName("Muted")
        layout.addWidget(heading)
        layout.addWidget(description)

        connection_panel = QFrame()
        connection_panel.setObjectName("Panel")
        connection_layout = QVBoxLayout(connection_panel)
        connection_layout.setContentsMargins(22, 20, 22, 20)
        connection_layout.setSpacing(12)

        panel_heading = QLabel("OBS WEBSOCKET CONNECTION")
        panel_heading.setStyleSheet("font-weight: bold; color: #d8b8f2;")
        connection_layout.addWidget(panel_heading)

        self.obs_status_label = QLabel("● DISCONNECTED")
        self.obs_status_label.setStyleSheet("color: #e27d7d; font-weight: bold;")
        connection_layout.addWidget(self.obs_status_label)

        host_row = QHBoxLayout()
        host_label = QLabel("Host")
        host_label.setMinimumWidth(90)
        self.obs_host_input = QLineEdit("127.0.0.1")
        self.obs_host_input.setMinimumHeight(38)
        host_row.addWidget(host_label)
        host_row.addWidget(self.obs_host_input, 1)
        connection_layout.addLayout(host_row)

        port_row = QHBoxLayout()
        port_label = QLabel("Port")
        port_label.setMinimumWidth(90)
        self.obs_port_input = QLineEdit("4455")
        self.obs_port_input.setMinimumHeight(38)
        self.obs_port_input.setMaximumWidth(150)
        port_row.addWidget(port_label)
        port_row.addWidget(self.obs_port_input)
        port_row.addStretch()
        connection_layout.addLayout(port_row)

        password_row = QHBoxLayout()
        password_label = QLabel("WebSocket password")
        password_label.setMinimumWidth(150)
        self.obs_password_input = QLineEdit()
        self.obs_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.obs_password_input.setPlaceholderText(
            "Passwort aus den OBS-WebSocket-Einstellungen"
        )
        self.obs_password_input.setMinimumHeight(38)
        password_row.addWidget(password_label)
        password_row.addWidget(self.obs_password_input, 1)
        connection_layout.addLayout(password_row)

        button_row = QHBoxLayout()
        self.obs_connect_button = QPushButton("CONNECT OBS")
        self.obs_connect_button.setObjectName("ActionButton")
        self.obs_connect_button.clicked.connect(self.connect_obs)
        self.obs_disconnect_button = QPushButton("DISCONNECT")
        self.obs_disconnect_button.setObjectName("SecondaryButton")
        self.obs_disconnect_button.setEnabled(False)
        self.obs_disconnect_button.clicked.connect(self.disconnect_obs)
        self.obs_refresh_button = QPushButton("REFRESH STATUS")
        self.obs_refresh_button.setObjectName("SecondaryButton")
        self.obs_refresh_button.clicked.connect(self.refresh_obs)
        button_row.addWidget(self.obs_connect_button)
        button_row.addWidget(self.obs_disconnect_button)
        button_row.addWidget(self.obs_refresh_button)
        button_row.addStretch()
        connection_layout.addLayout(button_row)

        self.obs_version_label = QLabel("OBS-Version: Noch nicht verbunden")
        self.obs_version_label.setObjectName("Muted")
        connection_layout.addWidget(self.obs_version_label)
        layout.addWidget(connection_panel)

        scenes_panel = QFrame()
        scenes_panel.setObjectName("Panel")
        scenes_layout = QVBoxLayout(scenes_panel)
        scenes_layout.setContentsMargins(22, 20, 22, 20)
        scenes_layout.setSpacing(12)

        scenes_heading = QLabel("SCENE CONTROL")
        scenes_heading.setStyleSheet("font-weight: bold; color: #d8b8f2;")
        scenes_layout.addWidget(scenes_heading)

        self.obs_current_scene_label = QLabel("Aktuelle Szene: –")
        self.obs_current_scene_label.setObjectName("Muted")
        scenes_layout.addWidget(self.obs_current_scene_label)

        scene_row = QHBoxLayout()
        self.obs_scene_combo = QComboBox()
        self.obs_scene_combo.setMinimumHeight(40)
        self.obs_scene_combo.setPlaceholderText("Szene auswählen")
        self.obs_scene_combo.setEnabled(False)
        self.obs_scene_button = QPushButton("SWITCH SCENE")
        self.obs_scene_button.setObjectName("ActionButton")
        self.obs_scene_button.setEnabled(False)
        self.obs_scene_button.clicked.connect(self.switch_obs_scene)
        scene_row.addWidget(self.obs_scene_combo, 1)
        scene_row.addWidget(self.obs_scene_button)
        scenes_layout.addLayout(scene_row)
        layout.addWidget(scenes_panel)

        control_panel = QFrame()
        control_panel.setObjectName("Panel")
        control_layout = QVBoxLayout(control_panel)
        control_layout.setContentsMargins(22, 20, 22, 20)
        control_layout.setSpacing(12)

        control_heading = QLabel("STREAM & RECORDING CONTROL")
        control_heading.setStyleSheet("font-weight: bold; color: #d8b8f2;")
        control_layout.addWidget(control_heading)

        self.obs_stream_status_label = QLabel("Stream: UNKNOWN")
        self.obs_stream_status_label.setObjectName("Muted")
        self.obs_record_status_label = QLabel("Aufnahme: UNKNOWN")
        self.obs_record_status_label.setObjectName("Muted")
        control_layout.addWidget(self.obs_stream_status_label)
        control_layout.addWidget(self.obs_record_status_label)

        control_buttons = QHBoxLayout()
        self.obs_start_stream_button = QPushButton("START STREAM")
        self.obs_start_stream_button.setObjectName("ActionButton")
        self.obs_start_stream_button.clicked.connect(self.start_obs_stream)
        self.obs_stop_stream_button = QPushButton("STOP STREAM")
        self.obs_stop_stream_button.setObjectName("SecondaryButton")
        self.obs_stop_stream_button.clicked.connect(self.stop_obs_stream)
        self.obs_start_record_button = QPushButton("START RECORDING")
        self.obs_start_record_button.setObjectName("ActionButton")
        self.obs_start_record_button.clicked.connect(self.start_obs_recording)
        self.obs_stop_record_button = QPushButton("STOP RECORDING")
        self.obs_stop_record_button.setObjectName("SecondaryButton")
        self.obs_stop_record_button.clicked.connect(self.stop_obs_recording)
        for button in (self.obs_start_stream_button, self.obs_stop_stream_button,
                       self.obs_start_record_button, self.obs_stop_record_button):
            button.setEnabled(False)
            control_buttons.addWidget(button)
        control_layout.addLayout(control_buttons)
        layout.addWidget(control_panel)

        performance_panel = QFrame()
        performance_panel.setObjectName("Panel")
        performance_layout = QVBoxLayout(performance_panel)
        performance_layout.setContentsMargins(22, 20, 22, 20)
        performance_layout.setSpacing(12)
        performance_heading = QLabel("LIVE PERFORMANCE")
        performance_heading.setStyleSheet("font-weight: bold; color: #d8b8f2;")
        performance_layout.addWidget(performance_heading)

        performance_grid = QGridLayout()
        performance_grid.setSpacing(18)
        self.obs_fps_label = QLabel("FPS: –")
        self.obs_bitrate_label = QLabel("Bitrate: –")
        self.obs_cpu_label = QLabel("CPU: –")
        self.obs_dropped_label = QLabel("Ausgelassene Frames: –")
        self.obs_stream_time_label = QLabel("Streamzeit: –")
        self.obs_record_time_label = QLabel("Aufnahmezeit: –")
        for label in (self.obs_fps_label, self.obs_bitrate_label, self.obs_cpu_label,
                      self.obs_dropped_label, self.obs_stream_time_label, self.obs_record_time_label):
            label.setObjectName("Muted")
        performance_grid.addWidget(self.obs_fps_label, 0, 0)
        performance_grid.addWidget(self.obs_bitrate_label, 0, 1)
        performance_grid.addWidget(self.obs_cpu_label, 0, 2)
        performance_grid.addWidget(self.obs_dropped_label, 1, 0)
        performance_grid.addWidget(self.obs_stream_time_label, 1, 1)
        performance_grid.addWidget(self.obs_record_time_label, 1, 2)
        performance_layout.addLayout(performance_grid)
        layout.addWidget(performance_panel)
        layout.addStretch()

        # Load a previously saved password without exposing it in the UI.
        try:
            saved_password = keyring.get_password(
                "GothicTwitchControlCenter", "obs_websocket_password"
            )
            if saved_password:
                self.obs_password_input.setText(saved_password)
        except Exception:
            self.obs_password_input.setToolTip(
                "Windows Credential Manager ist momentan nicht verfügbar."
            )
        return page

    def _start_obs_request(self, operation, scene_name=None):
        if self.obs_worker is not None and self.obs_worker.isRunning():
            return

        host = self.obs_host_input.text().strip()
        port_text = self.obs_port_input.text().strip()
        if not host or not port_text.isdigit() or not (1 <= int(port_text) <= 65535):
            QMessageBox.warning(self, "OBS Manager", "Bitte prüfe Host und Port.")
            return

        password = self.obs_password_input.text()
        if not password:
            try:
                password = keyring.get_password(
                    "GothicTwitchControlCenter", "obs_websocket_password"
                ) or ""
            except Exception:
                password = ""

        self.obs_current_operation = operation
        if operation != "status":
            self.obs_connect_button.setEnabled(False)
            self.obs_refresh_button.setEnabled(False)

        if operation in {"connect", "refresh"}:
            self.obs_status_label.setText("● CONNECTING...")
            self.obs_status_label.setStyleSheet("color: #d6b66e; font-weight: bold;")

        # Lock all stream/record controls while a command is being processed.
        # The next status response will re-enable only actions that make sense.
        if operation in {"start_stream", "stop_stream", "start_record", "stop_record"}:
            self._set_obs_controls_enabled(False)
            pending_labels = {
                "start_stream": "● Stream: STARTING...",
                "stop_stream": "● Stream: STOPPING...",
                "start_record": "● Aufnahme: STARTING...",
                "stop_record": "● Aufnahme: STOPPING...",
            }
            if operation in {"start_stream", "stop_stream"}:
                self.obs_stream_status_label.setText(pending_labels[operation])
            else:
                self.obs_record_status_label.setText(pending_labels[operation])

        self.obs_worker = OBSWorker(operation, host, int(port_text), password, scene_name)
        self.obs_worker.result_received.connect(self.handle_obs_result)
        self.obs_worker.request_failed.connect(self.handle_obs_error)
        self.obs_worker.finished.connect(self.obs_worker_finished)
        self.obs_worker.start()

    def connect_obs(self):
        self._start_obs_request("connect")

    def refresh_obs(self):
        self._start_obs_request("refresh")

    def switch_obs_scene(self):
        scene_name = self.obs_scene_combo.currentText().strip()
        if not scene_name:
            return
        self._start_obs_request("switch_scene", scene_name)

    def handle_obs_result(self, result):
        self.obs_connected = True
        self.obs_status_label.setText("● CONNECTED")
        self.obs_status_label.setStyleSheet("color: #80d6a0; font-weight: bold;")
        version = result.get("obs_version") or "OBS Studio"
        websocket_version = result.get("websocket_version")
        version_text = f"OBS-Version: {version}"
        if websocket_version:
            version_text += f" | WebSocket: {websocket_version}"
        self.obs_version_label.setText(version_text)
        self.obs_card.set_value("CONNECTED", f"OBS Studio {version}")

        if "scenes" in result:
            current = self.obs_scene_combo.currentText()
            self.obs_scene_combo.clear()
            self.obs_scene_combo.addItems(result["scenes"])
            current_scene = result.get("current_scene", "")
            if current_scene:
                index = self.obs_scene_combo.findText(current_scene)
                if index >= 0:
                    self.obs_scene_combo.setCurrentIndex(index)
            self.obs_current_scene_label.setText(
                f"Aktuelle Szene: {current_scene or 'Nicht verfügbar'}"
            )
        elif result.get("current_scene"):
            self.obs_current_scene_label.setText(
                f"Aktuelle Szene: {result['current_scene']}"
            )
            index = self.obs_scene_combo.findText(result["current_scene"])
            if index >= 0:
                self.obs_scene_combo.setCurrentIndex(index)

        self.obs_scene_combo.setEnabled(self.obs_scene_combo.count() > 0)
        self.obs_scene_button.setEnabled(self.obs_scene_combo.count() > 0)
        self.obs_disconnect_button.setEnabled(True)
        self._set_obs_controls_enabled(True)
        self._update_obs_metrics(result)

        # Persist only after OBS has accepted the connection credentials.
        entered_password = self.obs_password_input.text()
        if entered_password:
            try:
                keyring.set_password(
                    "GothicTwitchControlCenter",
                    "obs_websocket_password",
                    entered_password,
                )
            except Exception:
                self.obs_password_input.setToolTip(
                    "Verbindung steht, aber das Passwort konnte nicht im Windows Credential Manager gespeichert werden."
                )

    def _set_obs_controls_enabled(self, enabled):
        """Enable only OBS actions that match the latest known output state."""
        connected = bool(enabled and self.obs_connected)
        self.obs_start_stream_button.setEnabled(connected and not self.obs_stream_active)
        self.obs_stop_stream_button.setEnabled(connected and self.obs_stream_active)
        self.obs_start_record_button.setEnabled(connected and not self.obs_record_active)
        self.obs_stop_record_button.setEnabled(connected and self.obs_record_active)

    def refresh_obs_metrics(self):
        if self.obs_connected:
            self._start_obs_request("status")

    def _update_obs_metrics(self, result):
        if "stream_active" not in result:
            return
        stream_active = bool(result.get("stream_active", False))
        record_active = bool(result.get("record_active", False))
        self.obs_stream_active = stream_active
        self.obs_record_active = record_active
        stream_status_text = "● Stream: LIVE" if stream_active else "● Stream: OFFLINE"
        record_status_text = "● Aufnahme: RECORDING" if record_active else "● Aufnahme: INACTIVE"
        self.obs_stream_status_label.setText(stream_status_text)
        self.obs_record_status_label.setText(record_status_text)
        if hasattr(self, "dashboard_obs_stream_label"):
            self.dashboard_obs_stream_label.setText(stream_status_text)
            self.dashboard_obs_record_label.setText(record_status_text)
        self.obs_stream_status_label.setStyleSheet(
            "color: #80d6a0; font-weight: bold;" if stream_active
            else "color: #a99bb8; font-weight: bold;"
        )
        self.obs_record_status_label.setStyleSheet(
            "color: #e27d7d; font-weight: bold;" if record_active
            else "color: #a99bb8; font-weight: bold;"
        )
        self._set_obs_controls_enabled(True)

        fps = result.get("fps", 0.0)
        cpu = result.get("cpu_usage", 0.0)
        self.obs_fps_label.setText(f"FPS: {fps:.1f}")
        self.obs_cpu_label.setText(f"CPU: {cpu:.1f}%")
        if hasattr(self, "dashboard_obs_fps_label"):
            self.dashboard_obs_fps_label.setText(f"FPS: {fps:.1f}")
            self.dashboard_obs_cpu_label.setText(f"CPU: {cpu:.1f}%")
        self.obs_dropped_label.setText(
            "Ausgelassene Frames: "
            f"Render {result.get('render_skipped_frames', result.get('render_missed_frames', 0))} | "
            f"Output {result.get('output_skipped_frames', 0)}"
        )
        self.obs_stream_time_label.setText(
            f"Streamzeit: {result.get('stream_timecode', '00:00:00')}"
            if stream_active else "Streamzeit: –"
        )
        self.obs_record_time_label.setText(
            f"Aufnahmezeit: {result.get('record_timecode', '00:00:00')}"
            if record_active else "Aufnahmezeit: –"
        )

        current_bytes = result.get("stream_bytes")
        now = time.monotonic()
        if stream_active and current_bytes is not None:
            if self.obs_previous_bytes is not None and self.obs_previous_sample_time is not None:
                elapsed = now - self.obs_previous_sample_time
                delta = current_bytes - self.obs_previous_bytes
                if elapsed > 0 and delta >= 0:
                    self.obs_bitrate_kbps = (delta * 8) / elapsed / 1000
            self.obs_previous_bytes = current_bytes
            self.obs_previous_sample_time = now
            self.obs_bitrate_label.setText(f"Bitrate: {self.obs_bitrate_kbps:,.0f} kbit/s")
            if hasattr(self, "dashboard_obs_bitrate_label"):
                self.dashboard_obs_bitrate_label.setText(
                    f"Bitrate: {self.obs_bitrate_kbps:,.0f} kbit/s"
                )
        else:
            self.obs_previous_bytes = None
            self.obs_previous_sample_time = None
            self.obs_bitrate_kbps = 0.0
            self.obs_bitrate_label.setText("Bitrate: – (Stream offline)")
            if hasattr(self, "dashboard_obs_bitrate_label"):
                self.dashboard_obs_bitrate_label.setText("Bitrate: –")

        render_dropped = int(
            result.get("render_skipped_frames", result.get("render_missed_frames", 0)) or 0
        )
        output_dropped = int(result.get("output_skipped_frames", 0) or 0)
        dropped_text = (
            f"Frames: Render {render_dropped} | Output {output_dropped}"
        )
        if hasattr(self, "dashboard_obs_dropped_label"):
            self.dashboard_obs_dropped_label.setText(dropped_text)

        self._update_obs_warnings(
            stream_active=stream_active,
            fps=fps,
            cpu=cpu,
            render_dropped=render_dropped,
            output_dropped=output_dropped,
        )

    def _update_obs_warnings(
        self, stream_active, fps, cpu, render_dropped, output_dropped
    ):
        if not hasattr(self, "dashboard_obs_warning_label"):
            return

        warnings = []
        if stream_active and fps < 55.0:
            warnings.append(f"Niedrige FPS ({fps:.1f})")

        if cpu >= 80.0:
            warnings.append(f"Hohe CPU-Auslastung ({cpu:.1f} %)")

        previous_render = self.obs_previous_render_dropped
        previous_output = self.obs_previous_output_dropped

        if stream_active:
            if previous_render is not None and render_dropped > previous_render:
                warnings.append("Render-Frames werden ausgelassen")
            if previous_output is not None and output_dropped > previous_output:
                warnings.append("Output-Frames werden ausgelassen")

        self.obs_previous_render_dropped = render_dropped
        self.obs_previous_output_dropped = output_dropped

        if warnings:
            self.dashboard_obs_warning_label.setText(
                "⚠ WARNUNG: " + " · ".join(warnings)
            )
            self.dashboard_obs_warning_label.setStyleSheet(
                "color: #f0a36b; font-weight: bold;"
            )
        else:
            self.dashboard_obs_warning_label.setText(
                "✓ Keine aktuellen OBS-Warnungen"
            )
            self.dashboard_obs_warning_label.setStyleSheet(
                "color: #80d6a0; font-weight: bold;"
            )

    def start_obs_stream(self):
        if not self.obs_connected or self.obs_stream_active:
            return
        self._start_obs_request("start_stream")

    def stop_obs_stream(self):
        if not self.obs_connected or not self.obs_stream_active:
            return
        answer = QMessageBox.question(
            self, "Stream stoppen?", "Möchtest du deinen Livestream wirklich beenden?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start_obs_request("stop_stream")

    def start_obs_recording(self):
        if not self.obs_connected or self.obs_record_active:
            return
        self._start_obs_request("start_record")

    def stop_obs_recording(self):
        if not self.obs_connected or not self.obs_record_active:
            return
        answer = QMessageBox.question(
            self, "Aufnahme stoppen?", "Möchtest du die Aufnahme wirklich beenden?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start_obs_request("stop_record")

    def handle_obs_error(self, message):
        failed_operation = self.obs_current_operation
        self.obs_connected = False
        self.obs_stream_active = False
        self.obs_record_active = False
        self.obs_status_label.setText("● CONNECTION FAILED")
        self.obs_status_label.setStyleSheet("color: #e27d7d; font-weight: bold;")
        self.obs_card.set_value("DISCONNECTED", "OBS-Verbindung fehlgeschlagen")
        self.obs_disconnect_button.setEnabled(False)
        self.obs_scene_combo.setEnabled(False)
        self.obs_scene_button.setEnabled(False)
        self._set_obs_controls_enabled(False)
        self.obs_previous_render_dropped = None
        self.obs_previous_output_dropped = None
        if hasattr(self, "dashboard_obs_warning_label"):
            self.dashboard_obs_warning_label.setText(
                "OBS nicht verbunden – Warnüberwachung pausiert"
            )
            self.dashboard_obs_warning_label.setStyleSheet(
                "color: #a99bb8;"
            )
        if failed_operation != "status":
            QMessageBox.warning(self, "OBS Manager", message)

    def obs_worker_finished(self):
        worker = self.obs_worker
        if worker is not None:
            worker.deleteLater()
        self.obs_worker = None
        self.obs_current_operation = None
        self.obs_connect_button.setEnabled(True)
        self.obs_refresh_button.setEnabled(True)

    def disconnect_obs(self):
        self.obs_connected = False
        self.obs_stream_active = False
        self.obs_record_active = False
        self.obs_status_label.setText("● DISCONNECTED")
        self.obs_status_label.setStyleSheet("color: #e27d7d; font-weight: bold;")
        self.obs_version_label.setText("OBS-Version: Nicht verbunden")
        self.obs_current_scene_label.setText("Aktuelle Szene: –")
        self.obs_scene_combo.clear()
        self.obs_scene_combo.setEnabled(False)
        self.obs_scene_button.setEnabled(False)
        self.obs_disconnect_button.setEnabled(False)
        self._set_obs_controls_enabled(False)
        self.obs_card.set_value("DISCONNECTED", "OBS nicht verbunden")
        self.obs_stream_status_label.setText("Stream: UNKNOWN")
        self.obs_record_status_label.setText("Aufnahme: UNKNOWN")
        self.obs_fps_label.setText("FPS: –")
        self.obs_bitrate_label.setText("Bitrate: –")
        self.obs_cpu_label.setText("CPU: –")
        self.obs_dropped_label.setText("Ausgelassene Frames: –")
        self.obs_stream_time_label.setText("Streamzeit: –")
        self.obs_record_time_label.setText("Aufnahmezeit: –")
        if hasattr(self, "dashboard_obs_stream_label"):
            self.dashboard_obs_stream_label.setText("● Stream: UNKNOWN")
            self.dashboard_obs_record_label.setText("● Aufnahme: UNKNOWN")
            self.dashboard_obs_fps_label.setText("FPS: –")
            self.dashboard_obs_bitrate_label.setText("Bitrate: –")
            self.dashboard_obs_cpu_label.setText("CPU: –")
            self.dashboard_obs_dropped_label.setText("Frames: –")
        self.obs_previous_bytes = None
        self.obs_previous_sample_time = None
        self.obs_previous_render_dropped = None
        self.obs_previous_output_dropped = None
        if hasattr(self, "dashboard_obs_warning_label"):
            self.dashboard_obs_warning_label.setText(
                "OBS nicht verbunden – Warnüberwachung pausiert"
            )
            self.dashboard_obs_warning_label.setStyleSheet(
                "color: #a99bb8;"
            )

    def create_module_page(self, module_name):

        page = QWidget()

        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 25, 30, 25)
        layout.setSpacing(20)

        title = QLabel(module_name)
        title.setObjectName("PageTitle")

        description = QLabel(
            f"Verwalte hier deine {module_name} Einstellungen."
        )
        description.setObjectName("Muted")

        layout.addWidget(title)
        layout.addWidget(description)

        panel = QFrame()
        panel.setObjectName("Panel")

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(25, 25, 25, 25)

        heading = QLabel(f"{module_name.upper()} MODULE")
        heading.setStyleSheet(
            "font-size: 13pt; font-weight: bold; "
            "color: #d8b8f2;"
        )

        information = QLabel(
            "Dieses Modul ist vorbereitet.\n\n"
            "Die eigentlichen Funktionen werden "
            "in den kommenden Entwicklungsphasen "
            "implementiert."
        )
        information.setObjectName("Muted")
        information.setWordWrap(True)

        panel_layout.addWidget(heading)
        panel_layout.addSpacing(15)
        panel_layout.addWidget(information)
        panel_layout.addStretch()

        layout.addWidget(panel, 1)

        return page

    def create_dashboard(self):

        page = QWidget()

        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 25, 30, 25)
        layout.setSpacing(20)

        heading = QLabel("Dashboard")
        heading.setObjectName("PageTitle")

        description = QLabel(
            "Willkommen zurück. Hier ist deine Streaming-Übersicht."
        )
        description.setObjectName("Muted")

        layout.addWidget(heading)
        layout.addWidget(description)

        cards = QGridLayout()
        cards.setSpacing(15)

        self.twitch_card = StatusCard(
            "TWITCH STATUS",
            "OFFLINE",
            "Noch kein Account verbunden"
        )

        self.obs_card = StatusCard(
            "OBS STATUS",
            "DISCONNECTED",
            "OBS nicht verbunden"
        )

        self.viewer_card = StatusCard(
            "VIEWERS",
            "0",
            "Aktuelle Zuschauer"
        )

        self.follower_card = StatusCard(
            "FOLLOWERS",
            "0",
            "Noch keine Daten geladen"
        )

        cards.addWidget(self.twitch_card, 0, 0)
        cards.addWidget(self.obs_card, 0, 1)
        cards.addWidget(self.viewer_card, 0, 2)
        cards.addWidget(self.follower_card, 0, 3)

        layout.addLayout(cards)

        obs_overview_panel = QFrame()
        obs_overview_panel.setObjectName("Panel")
        obs_overview_layout = QVBoxLayout(obs_overview_panel)
        obs_overview_layout.setContentsMargins(20, 18, 20, 18)
        obs_overview_layout.setSpacing(12)

        obs_overview_heading = QLabel("OBS LIVE OVERVIEW")
        obs_overview_heading.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )
        obs_overview_layout.addWidget(obs_overview_heading)

        obs_overview_grid = QGridLayout()
        obs_overview_grid.setSpacing(12)
        self.dashboard_obs_stream_label = QLabel("● Stream: UNKNOWN")
        self.dashboard_obs_record_label = QLabel("● Aufnahme: UNKNOWN")
        self.dashboard_obs_fps_label = QLabel("FPS: –")
        self.dashboard_obs_bitrate_label = QLabel("Bitrate: –")
        self.dashboard_obs_cpu_label = QLabel("CPU: –")
        self.dashboard_obs_dropped_label = QLabel("Frames: –")
        for label in (
            self.dashboard_obs_stream_label,
            self.dashboard_obs_record_label,
            self.dashboard_obs_fps_label,
            self.dashboard_obs_bitrate_label,
            self.dashboard_obs_cpu_label,
            self.dashboard_obs_dropped_label,
        ):
            label.setObjectName("Muted")
        obs_overview_grid.addWidget(self.dashboard_obs_stream_label, 0, 0)
        obs_overview_grid.addWidget(self.dashboard_obs_record_label, 0, 1)
        obs_overview_grid.addWidget(self.dashboard_obs_fps_label, 1, 0)
        obs_overview_grid.addWidget(self.dashboard_obs_bitrate_label, 1, 1)
        obs_overview_grid.addWidget(self.dashboard_obs_cpu_label, 2, 0)
        obs_overview_grid.addWidget(self.dashboard_obs_dropped_label, 2, 1)
        obs_overview_layout.addLayout(obs_overview_grid)

        self.dashboard_obs_warning_label = QLabel(
            "OBS nicht verbunden – Warnüberwachung pausiert"
        )
        self.dashboard_obs_warning_label.setObjectName("Muted")
        self.dashboard_obs_warning_label.setWordWrap(True)
        obs_overview_layout.addWidget(self.dashboard_obs_warning_label)

        layout.addWidget(obs_overview_panel)

        account_panel = QFrame()
        account_panel.setObjectName("Panel")

        account_layout = QVBoxLayout(account_panel)
        account_layout.setContentsMargins(20, 20, 20, 20)

        account_heading = QLabel("TWITCH ACCOUNT")
        account_heading.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )

        self.account_name_label = QLabel(
            "Kein Twitch-Account verbunden"
        )
        self.account_name_label.setObjectName("AccountName")

        self.account_detail_label = QLabel(
            "Verbinde deinen Twitch-Account, um loszulegen."
        )
        self.account_detail_label.setObjectName("Muted")

        self.account_detail_label.setWordWrap(True)

        account_layout.addWidget(account_heading)
        account_layout.addSpacing(12)
        account_layout.addWidget(self.account_name_label)
        account_layout.addWidget(self.account_detail_label)

        layout.addWidget(account_panel)

        activity_panel = QFrame()
        activity_panel.setObjectName("Panel")

        activity_layout = QVBoxLayout(activity_panel)
        activity_layout.setContentsMargins(20, 20, 20, 20)

        activity_title = QLabel("LETZTE AKTIVITÄTEN")
        activity_title.setStyleSheet(
            "font-weight: bold; color: #d8b8f2;"
        )

        activity_text = QLabel(
            "Noch keine Aktivitäten vorhanden.\n\n"
            "Sobald Twitch und OBS verbunden sind, "
            "erscheinen hier deine Stream-Ereignisse."
        )
        activity_text.setObjectName("Muted")
        activity_text.setWordWrap(True)

        activity_layout.addWidget(activity_title)
        activity_layout.addSpacing(15)
        activity_layout.addWidget(activity_text)
        activity_layout.addStretch()

        layout.addWidget(activity_panel, 1)

        actions = QHBoxLayout()

        self.twitch_button = QPushButton("CONNECT TWITCH")
        self.twitch_button.setObjectName("ActionButton")
        self.twitch_button.clicked.connect(
            self.connect_twitch
        )

        obs_button = QPushButton("OPEN OBS MANAGER")
        obs_button.setObjectName("SecondaryButton")
        obs_button.clicked.connect(lambda: self.navigate("OBS Manager"))

        overlay_button = QPushButton("MANAGE OVERLAYS")
        overlay_button.setObjectName("SecondaryButton")

        actions.addWidget(self.twitch_button)
        actions.addWidget(obs_button)
        actions.addWidget(overlay_button)
        actions.addStretch()

        layout.addLayout(actions)

        return page

    def connect_twitch(self):

        url = f"{API_BASE_URL}/auth/twitch/start"

        opened = QDesktopServices.openUrl(
            QUrl(url)
        )

        if opened:
            self.twitch_button.setText(
                "WAITING FOR TWITCH..."
            )

            self.account_detail_label.setText(
                "Der Twitch-Login wurde im Browser geöffnet."
            )
        else:
            self.account_detail_label.setText(
                "Der Browser konnte nicht geöffnet werden."
            )

    def refresh_twitch_status(self):

        if self.status_worker is not None:
            if self.status_worker.isRunning():
                return

        self.status_worker = StatusWorker()

        self.status_worker.status_received.connect(
            self.update_twitch_status
        )

        self.status_worker.request_failed.connect(
            self.handle_status_error
        )

        self.status_worker.finished.connect(
            self.status_worker_finished
        )

        self.status_worker.start()

    def status_worker_finished(self):

        worker = self.status_worker

        if worker is not None:
            worker.deleteLater()

        self.status_worker = None

    def handle_status_error(self, message):

        self.backend_status_label.setText(
            "● BACKEND OFFLINE"
        )

        self.backend_status_label.setStyleSheet(
            "color: #e27d7d;"
        )

        self.twitch_card.set_value(
            "UNKNOWN",
            "Backend nicht erreichbar"
        )

        self.account_detail_label.setText(
            message + ". Bitte starte zuerst den FastAPI-Server."
        )

        self.twitch_button.setText("CONNECT TWITCH")

    def update_twitch_status(self, data):

        self.backend_status_label.setText(
            "● BACKEND ONLINE"
        )

        self.backend_status_label.setStyleSheet(
            "color: #80d6a0;"
        )

        self.twitch_accounts = data.get(
            "accounts",
            [],
        )

        if not self.twitch_accounts:

            self.twitch_card.set_value(
                "OFFLINE",
                "Noch kein Account verbunden"
            )

            self.account_name_label.setText(
                "Kein Twitch-Account verbunden"
            )

            self.account_detail_label.setText(
                "Verbinde deinen Twitch-Account, um loszulegen."
            )

            self.twitch_button.setText(
                "CONNECT TWITCH"
            )

            self.render_twitch_accounts()
            return

        account = self.twitch_accounts[0]

        display_name = account.get(
            "display_name",
            account.get("login", "Twitch Account"),
        )

        login = account.get("login", "")

        self.twitch_card.set_value(
            "CONNECTED",
            f"{len(self.twitch_accounts)} Account(s) verbunden"
        )

        self.account_name_label.setText(
            display_name
        )

        self.account_detail_label.setText(
            f"@{login}\n"
            f"User ID: {account.get('user_id', '')}"
        )

        self.twitch_button.setText(
            "CONNECT ANOTHER ACCOUNT"
        )

        self.render_twitch_accounts()
        self.refresh_stream_data()

    def closeEvent(self, event):

        self.status_timer.stop()
        self.stream_refresh_timer.stop()
        self.obs_metrics_timer.stop()

        if self.status_worker is not None:
            if self.status_worker.isRunning():
                self.status_worker.wait(3500)

        if self.disconnect_worker is not None:
            if self.disconnect_worker.isRunning():
                self.disconnect_worker.wait(5500)

        for worker in (
            self.channel_worker,
            self.category_worker,
            self.channel_update_worker,
            self.obs_worker,
        ):
            if worker is not None and worker.isRunning():
                worker.wait(5500)

        event.accept()


