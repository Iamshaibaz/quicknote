# QuickNote

A small tray-icon note pad for Linux. Click the icon, jot something down, click away. Notes autosave.

Built with Python and PySide6 (Qt 6). Tested on KDE Plasma under Wayland.

## Features

- **Tray access**: click the tray icon to show or hide the window
- **Tabs**: keep several notes, each tab named after its first line
- **Autosave**: every change is saved automatically
- **Search**: filter all notes by text and highlight the matches
- **Reminders**: get a desktop notification for any note at a time you choose
- **Pin on top**: keep the window above other windows

## Install

```bash
git clone git@github.com:Iamshaibaz/quicknote.git
cd quicknote
pip install PySide6
```

## Run

```bash
python3 quicknote.py --show
```

`--show` opens the window right away. Without it, the app only puts its icon in the tray.

Running the command again while QuickNote is already open shows or hides the existing window instead of starting a second copy.

### Open it with a keyboard shortcut

Bind the run command to a key in your desktop settings. In KDE: System Settings → Shortcuts → Add Command, using `python3 /full/path/to/quicknote.py`. One key press then shows or hides your notes.

### Start at login

Create `~/.config/autostart/quicknote.desktop`:

```ini
[Desktop Entry]
Type=Application
Name=QuickNote
Exec=python3 /full/path/to/quicknote.py
```

Reminders only fire while QuickNote is running, so this is worth setting up. A reminder that came due while the app was closed fires the next time it starts.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `Ctrl+N` | New note |
| `Ctrl+W` | Delete the current note (asks first if it has text) |
| `Ctrl+F` | Search all notes |
| `Ctrl+R` | Set a reminder for the current note |
| `Esc` | Close search, or hide the window |

The buttons at the top right of the window do the same things: 🔍 search, ⏰ reminder, 📌 pin on top, + new note.

## Where notes are stored

`~/.local/share/quicknote/notes.json`. Copy this file to back up your notes or move them to another computer.

## Requirements

- Python 3
- PySide6
- A desktop with a system tray. On GNOME you need a tray extension (for example AppIndicator), since GNOME has no tray by default.

## Troubleshooting

**The window doesn't stay on top.** Wayland ignores "stay on top" requests from apps. On Wayland, QuickNote therefore runs through XWayland, which does honor them (only when a `DISPLAY` is available). To choose the backend yourself, set `QT_QPA_PLATFORM` (for example `QT_QPA_PLATFORM=wayland`) before starting the app.

**No tray icon.** Check that your desktop shows tray icons (see Requirements).
