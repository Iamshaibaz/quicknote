#!/usr/bin/env python3
"""QuickNote: tray-icon note pad. Click the tray icon to show/hide. Notes autosave."""
import json, os, sys
from datetime import datetime, timedelta
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QDateTime
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut, QTextCharFormat, QTextDocument
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QDateTimeEdit, QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QSystemTrayIcon, QTabWidget, QTextEdit, QToolButton, QWidget, QVBoxLayout)

SOCK = "quicknote-singleton"
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "quicknote" / "notes.json"


def title_of(text):
    line = text.strip().split("\n", 1)[0].strip()
    return (line[:20] + "…" if len(line) > 20 else line) or "New note"


class Win(QWidget):
    def __init__(self):
        super().__init__()
        self.tray = None
        self.pinned = False
        self.setWindowTitle("QuickNote")
        self.resize(420, 480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # search bar (Ctrl+F)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search all notes…  (Esc to close)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.run_search)
        self.search.hide()
        lay.addWidget(self.search)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        lay.addWidget(self.tabs)

        # corner buttons: search, reminder, pin, new
        box = QWidget()
        bl = QHBoxLayout(box)
        bl.setContentsMargins(0, 0, 2, 0)
        bl.setSpacing(0)

        def btn(text, tip, slot, checkable=False):
            b = QToolButton(text=text)
            b.setToolTip(tip)
            b.setCheckable(checkable)
            b.setAutoRaise(True)
            b.clicked.connect(slot)
            bl.addWidget(b)
            return b
        btn("🔍", "Search (Ctrl+F)", self.toggle_search)
        btn("⏰", "Set reminder for this note (Ctrl+R)", self.set_reminder)
        self.pin_btn = btn("📌", "Keep on top of other windows", self.set_pinned, True)
        btn("+", "New note (Ctrl+N)", lambda: self.add_note("", focus=True))
        self.tabs.setCornerWidget(box, Qt.TopRightCorner)

        self.timer = QTimer(singleShot=True, interval=400, timeout=self.save)
        self.rem_timer = QTimer(interval=15000, timeout=self.check_reminders)
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: self.add_note("", focus=True))
        QShortcut(QKeySequence("Ctrl+W"), self, lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+F"), self, self.toggle_search)
        QShortcut(QKeySequence("Ctrl+R"), self, self.set_reminder)
        self.load()
        self.rem_timer.start()
        QTimer.singleShot(1500, self.check_reminders)

    # ---- notes ----
    def add_note(self, text, focus=False, remind=None):
        ed = QPlainTextEdit(text)
        ed.remind = remind  # datetime or None
        ed.setFrameShape(QPlainTextEdit.NoFrame)
        ed.setPlaceholderText("Type a note… (autosaves, Esc to hide)")
        ed.textChanged.connect(lambda e=ed: self.changed(e))
        i = self.tabs.addTab(ed, "")
        self.retitle(ed)
        if focus:
            self.search.clear()
            self.tabs.setCurrentIndex(i)
            ed.setFocus()

    def retitle(self, ed):
        i = self.tabs.indexOf(ed)
        if i >= 0:
            self.tabs.setTabText(i, ("⏰ " if ed.remind else "") + title_of(ed.toPlainText()))

    def changed(self, ed):
        self.retitle(ed)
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

    # ---- search ----
    def toggle_search(self):
        if self.search.isVisible():
            self.close_search()
        else:
            self.search.show()
            self.search.setFocus()
            self.search.selectAll()

    def close_search(self):
        self.search.clear()
        self.search.hide()
        self.tabs.currentWidget().setFocus()

    def run_search(self, q):
        q = q.strip()
        first = -1
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            hits = []
            if q:
                doc = ed.document()
                cur = doc.find(q)
                while not cur.isNull():
                    sel = QTextEdit.ExtraSelection()
                    sel.cursor = cur
                    sel.format.setBackground(QColor("#f5d142"))
                    sel.format.setForeground(QColor("#000000"))
                    hits.append(sel)
                    cur = doc.find(q, cur)
            ed.setExtraSelections(hits)
            show = bool(hits) or not q
            self.tabs.setTabVisible(i, show)
            if hits and first < 0:
                first = i
        if q and first >= 0 and not self.tabs.currentWidget().extraSelections():
            self.tabs.setCurrentIndex(first)
        self.search.setStyleSheet("" if first >= 0 or not q else "QLineEdit{background:#5a2d2d;color:white}")

    # ---- pin on top ----
    def set_pinned(self, on, save=True):
        self.pinned = bool(on)
        self.pin_btn.setChecked(self.pinned)
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.pinned)
        if was_visible:
            self.show()
        if save:
            self.save()

    # ---- reminders ----
    def set_reminder(self):
        ed = self.tabs.currentWidget()
        dlg = QDialog(self)
        dlg.setWindowTitle("Reminder")
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel("Remind me about this note at:"))
        dt = QDateTimeEdit(QDateTime.fromSecsSinceEpoch(int((ed.remind or datetime.now() + timedelta(minutes=10)).timestamp())))
        dt.setCalendarPopup(True)
        dt.setDisplayFormat("ddd d MMM yyyy  HH:mm")
        v.addWidget(dt)
        quick = QHBoxLayout()
        for label, mins in (("+10 min", 10), ("+1 hour", 60), ("Tomorrow 9:00", None)):
            b = QPushButton(label)
            def pick(_=False, m=mins):
                if m is None:
                    t = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
                else:
                    t = datetime.now() + timedelta(minutes=m)
                dt.setDateTime(QDateTime.fromSecsSinceEpoch(int(t.timestamp())))
            b.clicked.connect(pick)
            quick.addWidget(b)
        v.addLayout(quick)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        clear = bb.addButton("Remove reminder", QDialogButtonBox.DestructiveRole)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        clear.clicked.connect(lambda: dlg.done(2))
        v.addWidget(bb)
        r = dlg.exec()
        if r == QDialog.Accepted:
            ed.remind = datetime.fromtimestamp(dt.dateTime().toSecsSinceEpoch())
        elif r == 2:
            ed.remind = None
        else:
            return
        self.retitle(ed)
        self.save()

    def check_reminders(self):
        now = datetime.now()
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            if ed.remind and ed.remind <= now:
                ed.remind = None
                self.retitle(ed)
                self.save()
                if self.tray:
                    self.tray.showMessage("QuickNote reminder", title_of(ed.toPlainText()) + "\n" +
                                          ed.toPlainText().strip()[:120], QSystemTrayIcon.Information, 15000)
                self.search.clear()
                self.show()
                self.tabs.setCurrentIndex(i)
                self.raise_()
                self.activateWindow()

    # ---- storage ----
    def save(self):
        data = {"current": self.tabs.currentIndex(), "pinned": self.pinned,
                "notes": [{"text": self.tabs.widget(i).toPlainText(),
                           "remind": self.tabs.widget(i).remind.isoformat() if self.tabs.widget(i).remind else None}
                          for i in range(self.tabs.count())]}
        DATA.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATA.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.replace(DATA)

    def load(self):
        try:
            d = json.loads(DATA.read_text())
            for n in d["notes"]:
                if isinstance(n, str):  # old format
                    n = {"text": n, "remind": None}
                self.add_note(n["text"], remind=datetime.fromisoformat(n["remind"]) if n.get("remind") else None)
            self.tabs.setCurrentIndex(d.get("current", 0))
            if d.get("pinned"):
                self.set_pinned(True, save=False)
        except Exception:
            pass
        if not self.tabs.count():
            self.add_note("")
        self.tabs.currentChanged.connect(lambda _: self.timer.start())

    # ---- window ----
    def toggle(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()
            self.tabs.currentWidget().setFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_search() if self.search.isVisible() else self.hide()
        else:
            super().keyPressEvent(e)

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

    if os.environ.get('DISPLAY') and os.environ.get('XDG_SESSION_TYPE') == 'wayland':
        os.environ.setdefault('QT_QPA_PLATFORM', 'xcb')  # Wayland ignores 'stay on top'; XWayland honours it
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
    win.tray = tray

    if "--show" in sys.argv:
        win.toggle()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
