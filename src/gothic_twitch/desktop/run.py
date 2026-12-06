
import sys

from PySide6.QtWidgets import QApplication
from gothic_twitch.desktop.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Gothic Twitch Control Center")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
