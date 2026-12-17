#!/usr/bin/env python3
"""QuickNote: tray-icon note pad. Click the tray icon to show/hide. Notes autosave."""
import json, os, sys
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QMenu, QMessageBox, QPlainTextEdit,
                               QSystemTrayIcon, QTabWidget, QToolButton, QWidget, QVBoxLayout)

SOCK = "quicknote-singleton"
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "quicknote" / "notes.json"


def title_of(text):
    line = text.strip().split("\n", 1)[0].strip()
    return (line[:20] + "…" if len(line) > 20 else line) or "New note"


class Win(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("QuickNote")
        self.resize(420, 480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        add = QToolButton(text="+")
        add.setToolTip("New note (Ctrl+N)")
        add.clicked.connect(lambda: self.add_note("", focus=True))
        self.tabs.setCornerWidget(add, Qt.TopRightCorner)
        lay.addWidget(self.tabs)
        self.timer = QTimer(singleShot=True, interval=400, timeout=self.save)
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: self.add_note("", focus=True))
        QShortcut(QKeySequence("Ctrl+W"), self, lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Escape"), self, self.hide)
        self.load()

    def add_note(self, text, focus=False):
        ed = QPlainTextEdit(text)
        ed.setFrameShape(QPlainTextEdit.NoFrame)
        ed.setPlaceholderText("Type a note… (autosaves, Esc to hide)")
        ed.textChanged.connect(lambda e=ed: self.changed(e))
        i = self.tabs.addTab(ed, title_of(text))
        if focus:
            self.tabs.setCurrentIndex(i)
            ed.setFocus()

    def changed(self, ed):
        i = self.tabs.indexOf(ed)
        if i >= 0:
            self.tabs.setTabText(i, title_of(ed.toPlainText()))
        self.timer.start()

    def close_tab(self, i):
        ed = self.tabs.widget(i)
        if ed.toPlainText().strip() and QMessageBox.question(
                self, "Delete note", "Delete this note?") != QMessageBox.Yes:
            return
        self.tabs.removeTab(i)
        if not self.tabs.count():
            self.add_note("")
        self.save()

    def save(self):
        data = {"current": self.tabs.currentIndex(),
                "notes": [self.tabs.widget(i).toPlainText() for i in range(self.tabs.count())]}
        DATA.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATA.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.replace(DATA)

    def load(self):
        try:
            d = json.loads(DATA.read_text())
            for t in d["notes"]:
                self.add_note(t)
            self.tabs.setCurrentIndex(d.get("current", 0))
        except Exception:
            pass
        if not self.tabs.count():
            self.add_note("")
        self.tabs.currentChanged.connect(lambda _: self.timer.start())

    def toggle(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()
            self.tabs.currentWidget().setFocus()

    def closeEvent(self, e):
        self.save()
        e.ignore()
        self.hide()


def main():
    sock = QLocalSocket()
    sock.connectToServer(SOCK)
    if sock.waitForConnected(300):  # already running: tell it to toggle
        sock.write(b"toggle")
        sock.waitForBytesWritten(300)
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("QuickNote")
    app.setDesktopFileName("quicknote")
    app.setQuitOnLastWindowClosed(False)
    icon = QIcon.fromTheme("accessories-text-editor", QIcon.fromTheme("text-x-generic"))
    app.setWindowIcon(icon)

    win = Win()
    server = QLocalServer()
    QLocalServer.removeServer(SOCK)
    server.listen(SOCK)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.toggle()))

    tray = QSystemTrayIcon(icon)
    tray.setToolTip("QuickNote")
    menu = QMenu()
    menu.addAction("Show / hide", win.toggle)
    menu.addAction("New note", lambda: (win.show(), win.add_note("", focus=True), win.activateWindow()))
    menu.addSeparator()
    menu.addAction("Quit", lambda: (win.save(), app.quit()))
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: win.toggle() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.MiddleClick) else None)
    tray.show()

    if "--show" in sys.argv:
        win.toggle()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
