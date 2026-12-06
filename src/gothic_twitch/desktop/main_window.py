
import sys
import httpx

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QGridLayout,
    QStackedWidget,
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
        self.twitch_accounts = []

        self.setup_ui()

        # Refresh account status every 5 seconds.
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(
            self.refresh_twitch_status
        )
        self.status_timer.start(5000)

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

        version = QLabel("VERSION 1.0.0-ALPHA.2")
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

        obs_button = QPushButton("CONNECT OBS")
        obs_button.setObjectName("SecondaryButton")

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

    def closeEvent(self, event):

        self.status_timer.stop()

        if self.status_worker is not None:
            if self.status_worker.isRunning():
                self.status_worker.wait(3500)

        event.accept()


