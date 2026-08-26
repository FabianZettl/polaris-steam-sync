"""PyQt6 GUI: scan the Steam library and add selected games to Polaris."""

import sys
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from polaris_client import PolarisClient, PolarisConfig, PolarisError, load_api_key
from steam_scanner import SteamGame, scan_installed_games


class ScanWorker(QThread):
    finished_ok = pyqtSignal(list)
    failed = pyqtSignal(str)

    def run(self):
        try:
            games = scan_installed_games()
            self.finished_ok.emit(games)
        except Exception as e:
            self.failed.emit(str(e))


class SyncWorker(QThread):
    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(int, int)
    failed = pyqtSignal(str)

    def __init__(self, client: PolarisClient, games: List[SteamGame], launch_mode: str):
        super().__init__()
        self.client = client
        self.games = games
        self.launch_mode = launch_mode

    def run(self):
        added, updated = 0, 0
        try:
            existing = self.client.get_apps()
            for game in self.games:
                uuid = self.client.find_app_uuid_by_steam_appid(game.appid, existing)
                self.client.add_or_update_steam_app(
                    name=game.name, appid=game.appid, uuid=uuid, launch_mode=self.launch_mode
                )
                if uuid:
                    updated += 1
                    self.progress.emit(f"Aktualisiert: {game.name}")
                else:
                    added += 1
                    self.progress.emit(f"Hinzugefügt: {game.name}")
                    existing.append({"source": "steam", "steam-appid": game.appid, "uuid": "pending"})
            self.finished_ok.emit(added, updated)
        except PolarisError as e:
            self.failed.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Polaris Steam Sync")
        self.resize(720, 640)

        self.games: List[SteamGame] = []
        self.client: Optional[PolarisClient] = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # --- Connection row ---
        conn_row = QHBoxLayout()
        conn_row.addWidget(QLabel("Host:"))
        self.host_input = QLineEdit("localhost")
        self.host_input.setFixedWidth(140)
        conn_row.addWidget(self.host_input)

        conn_row.addWidget(QLabel("Port:"))
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(47990)
        conn_row.addWidget(self.port_input)

        conn_row.addWidget(QLabel("API-Key:"))
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        prefilled = load_api_key()
        if prefilled:
            self.api_key_input.setText(prefilled)
        conn_row.addWidget(self.api_key_input)

        self.test_btn = QPushButton("Verbindung testen")
        self.test_btn.clicked.connect(self.on_test_connection)
        conn_row.addWidget(self.test_btn)
        layout.addLayout(conn_row)

        # --- Launch mode row ---
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Start-Modus:"))
        self.launch_mode = QComboBox()
        self.launch_mode.addItems(["big-picture", "direct"])
        mode_row.addWidget(self.launch_mode)
        mode_row.addStretch()

        self.scan_btn = QPushButton("Steam-Bibliothek scannen")
        self.scan_btn.clicked.connect(self.on_scan)
        mode_row.addWidget(self.scan_btn)

        self.select_all_btn = QPushButton("Alle auswählen")
        self.select_all_btn.clicked.connect(lambda: self.set_all_checked(True))
        mode_row.addWidget(self.select_all_btn)

        self.select_none_btn = QPushButton("Keine")
        self.select_none_btn.clicked.connect(lambda: self.set_all_checked(False))
        mode_row.addWidget(self.select_none_btn)
        layout.addLayout(mode_row)

        # --- Game list ---
        self.game_list = QListWidget()
        self.game_list.setIconSize(self._icon_size())
        layout.addWidget(self.game_list)

        # --- Sync button ---
        self.sync_btn = QPushButton("Ausgewählte zu Polaris hinzufügen")
        self.sync_btn.clicked.connect(self.on_sync)
        self.sync_btn.setEnabled(False)
        layout.addWidget(self.sync_btn)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Bereit. Klicke 'Steam-Bibliothek scannen'.")

    @staticmethod
    def _icon_size():
        from PyQt6.QtCore import QSize
        return QSize(48, 64)

    def _build_client(self) -> Optional[PolarisClient]:
        api_key = self.api_key_input.text().strip()
        if not api_key:
            QMessageBox.warning(self, "Kein API-Key", "Bitte API-Key eintragen (aus polaris_state.json).")
            return None
        config = PolarisConfig(
            host=self.host_input.text().strip() or "localhost",
            port=self.port_input.value(),
            api_key=api_key,
        )
        return PolarisClient(config)

    def on_test_connection(self):
        client = self._build_client()
        if not client:
            return
        self.status.showMessage("Teste Verbindung...")
        if client.test_connection():
            QMessageBox.information(self, "Erfolg", "Verbindung zu Polaris erfolgreich.")
            self.status.showMessage("Verbindung OK.")
        else:
            QMessageBox.critical(self, "Fehler", "Konnte keine Verbindung zu Polaris herstellen.")
            self.status.showMessage("Verbindung fehlgeschlagen.")

    def on_scan(self):
        self.scan_btn.setEnabled(False)
        self.status.showMessage("Scanne Steam-Bibliothek...")
        self.scan_worker = ScanWorker()
        self.scan_worker.finished_ok.connect(self.on_scan_done)
        self.scan_worker.failed.connect(self.on_scan_failed)
        self.scan_worker.start()

    def on_scan_failed(self, error: str):
        self.scan_btn.setEnabled(True)
        self.status.showMessage("Scan fehlgeschlagen.")
        QMessageBox.critical(self, "Fehler", f"Steam-Scan fehlgeschlagen: {error}")

    def on_scan_done(self, games: List[SteamGame]):
        self.games = games
        self.game_list.clear()
        for game in games:
            item = QListWidgetItem(f"{game.name}  ({game.appid})")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, game)
            if game.cover_path:
                pix = QPixmap(game.cover_path)
                if not pix.isNull():
                    item.setIcon(QIcon(pix))
            self.game_list.addItem(item)
        self.scan_btn.setEnabled(True)
        self.sync_btn.setEnabled(len(games) > 0)
        self.status.showMessage(f"{len(games)} installierte Spiele gefunden.")

    def set_all_checked(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.game_list.count()):
            self.game_list.item(i).setCheckState(state)

    def on_sync(self):
        client = self._build_client()
        if not client:
            return

        selected: List[SteamGame] = []
        for i in range(self.game_list.count()):
            item = self.game_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(item.data(Qt.ItemDataRole.UserRole))

        if not selected:
            QMessageBox.information(self, "Nichts ausgewählt", "Bitte mindestens ein Spiel auswählen.")
            return

        self.sync_btn.setEnabled(False)
        self.status.showMessage(f"Synchronisiere {len(selected)} Spiele...")
        self.sync_worker = SyncWorker(client, selected, self.launch_mode.currentText())
        self.sync_worker.progress.connect(lambda msg: self.status.showMessage(msg))
        self.sync_worker.finished_ok.connect(self.on_sync_done)
        self.sync_worker.failed.connect(self.on_sync_failed)
        self.sync_worker.start()

    def on_sync_done(self, added: int, updated: int):
        self.sync_btn.setEnabled(True)
        self.status.showMessage(f"Fertig: {added} hinzugefügt, {updated} aktualisiert.")
        QMessageBox.information(
            self, "Fertig", f"{added} Spiele hinzugefügt, {updated} aktualisiert.\nArtwork lädt Polaris automatisch nach."
        )

    def on_sync_failed(self, error: str):
        self.sync_btn.setEnabled(True)
        self.status.showMessage("Synchronisierung fehlgeschlagen.")
        QMessageBox.critical(self, "Fehler", f"Synchronisierung fehlgeschlagen: {error}")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
