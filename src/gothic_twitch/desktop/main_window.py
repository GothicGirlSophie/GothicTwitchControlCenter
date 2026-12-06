
from PySide6.QtCore import Qt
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
)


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


class StatusCard(QFrame):

    def __init__(self, title, value, description):
        super().__init__()

        self.setObjectName("Panel")
        self.setMinimumHeight(125)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)

        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")

        value_label = QLabel(value)
        value_label.setObjectName("CardValue")

        description_label = QLabel(description)
        description_label.setObjectName("Muted")

        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addWidget(description_label)
        layout.addStretch()


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Gothic Twitch Control Center")
        self.resize(1450, 900)
        self.setMinimumSize(1100, 700)

        self.setStyleSheet(STYLE)

        self.nav_buttons = []
        self.pages = {}

        self.setup_ui()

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

        version = QLabel("VERSION 1.0.0-ALPHA.1")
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

        status = QLabel("● SYSTEM ONLINE")
        status.setStyleSheet("color: #80d6a0;")

        profile = QLabel("GothicGirlSophie")
        profile.setStyleSheet("color: #c6b5d3;")

        layout.addWidget(status)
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

        cards.addWidget(
            StatusCard(
                "TWITCH STATUS",
                "OFFLINE",
                "Warte auf Verbindung"
            ), 0, 0
        )

        cards.addWidget(
            StatusCard(
                "OBS STATUS",
                "DISCONNECTED",
                "OBS nicht verbunden"
            ), 0, 1
        )

        cards.addWidget(
            StatusCard(
                "VIEWERS",
                "0",
                "Aktuelle Zuschauer"
            ), 0, 2
        )

        cards.addWidget(
            StatusCard(
                "FOLLOWERS",
                "0",
                "Noch keine Daten geladen"
            ), 0, 3
        )

        layout.addLayout(cards)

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

        twitch_button = QPushButton("CONNECT TWITCH")
        twitch_button.setObjectName("ActionButton")

        obs_button = QPushButton("CONNECT OBS")
        obs_button.setObjectName("SecondaryButton")

        overlay_button = QPushButton("MANAGE OVERLAYS")
        overlay_button.setObjectName("SecondaryButton")

        actions.addWidget(twitch_button)
        actions.addWidget(obs_button)
        actions.addWidget(overlay_button)
        actions.addStretch()

        layout.addLayout(actions)

        return page
