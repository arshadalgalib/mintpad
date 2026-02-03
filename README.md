# MintPad

A lightweight, native GTK notepad for Linux Mint with automatic saving and tabbed documents.

![MintPad](icons/mintpad.svg)

## Overview

MintPad is a **persistent scratchpad** with tabbed document support. You type, close, and reopen without ever thinking about saving. The application handles all data persistence automatically.

### Key Features

- ✅ **Tabbed Documents**: Open multiple documents in separate tabs
- ✅ **Auto-Save**: Text is saved automatically to internal storage (never overwrites your files)
- ✅ **File Operations**: New, Open, Save, Save As - classic Notepad behavior
- ✅ **Session Restore**: All tabs are restored when you reopen the app
- ✅ **Crash-Safe**: Uses atomic writes to prevent data loss
- ✅ **Native GTK3**: Follows your system theme (light/dark)
- ✅ **Lightweight**: Minimal memory footprint, instant startup

## Requirements

MintPad requires the following (pre-installed on Linux Mint):

- Python 3.8+
- GTK 3 (`python3-gi`, `gir1.2-gtk-3.0`)



## Screenshots

![MintPad Editor](screenshots/mintpad-main.png)



## Installation

### Quick Install (Recommended)

```bash
# Clone or download the repository
cd /path/to/MintPad

# Run the installation script
sudo ./install.sh
```

### Manual Install

```bash
# Copy the application
sudo cp notepad.py /usr/local/bin/mintpad
sudo chmod +x /usr/local/bin/mintpad

# Copy desktop entry
sudo cp mintpad.desktop /usr/share/applications/

# Copy icon
sudo mkdir -p /usr/share/icons/hicolor/scalable/apps/
sudo cp icons/mintpad.svg /usr/share/icons/hicolor/scalable/apps/

# Update caches
sudo gtk-update-icon-cache -f /usr/share/icons/hicolor/
sudo update-desktop-database /usr/share/applications/
```

### Build .deb Package

```bash
# Install build dependencies
sudo apt install debhelper devscripts

# Build the package
dpkg-buildpackage -us -uc -b

# Install the package
sudo dpkg -i ../mintpad_1.0.0-1_all.deb
```

## Usage

### Launch MintPad

- **From Menu**: Search for "MintPad" in the application menu
- **From Terminal**: Run `mintpad`

### File Operations

| Action | Description |
|--------|-------------|
| **New** (Ctrl+N) | Create a new empty tab |
| **Open** (Ctrl+O) | Open a file in a new tab |
| **Save** (Ctrl+S) | Save to the current file (or Save As if untitled) |
| **Save As** (Ctrl+Shift+S) | Save to a new location |
| **Close Tab** (Ctrl+W) | Close the current tab |

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+N | New document |
| Ctrl+O | Open file |
| Ctrl+S | Save |
| Ctrl+Shift+S | Save As |
| Ctrl+W | Close tab |
| Ctrl+Tab | Next tab |
| Ctrl+Shift+Tab | Previous tab |
| Ctrl+Q | Quit |
| Ctrl+C | Copy |
| Ctrl+V | Paste |
| Ctrl+X | Cut |
| Ctrl+Z | Undo |
| Ctrl+Y | Redo |
| Ctrl+A | Select All |

## Data Storage

MintPad stores data in `~/.local/share/mintpad/`:

| Path | Purpose |
|------|---------|
| `autosave/<uuid>.txt` | Auto-saved content for each tab |
| `session.json` | Tab state for session restore |
| `state.json` | Window geometry (position, size) |

### Important: Auto-Save vs Manual Save

- **Auto-save** writes to internal `autosave/` directory only
- **Your files are NEVER overwritten** unless you explicitly use Save or Save As
- This gives you the safety of auto-save plus control over your files

### Session Restore

When you close MintPad:
1. All tabs are auto-saved
2. Tab state (file paths, cursor positions) is saved
3. Window position and size are saved

When you reopen MintPad:
1. All tabs are restored from session
2. Auto-saved content is loaded
3. Cursor positions are restored
4. Window is positioned where you left it

### Crash Recovery

If MintPad crashes or your system powers off:
1. Reopen MintPad
2. Your work is restored from auto-save files
3. No data is lost

## Uninstallation

### Using the Script

```bash
sudo ./uninstall.sh
```

### Remove User Data (Optional)

```bash
rm -rf ~/.local/share/mintpad
```

## Technical Details

### Auto-Save Logic

1. User types in a tab's text area
2. `changed` signal is emitted by GtkTextBuffer
3. Previous save timer for that document is cancelled
4. New 500ms timer is scheduled
5. After 500ms of no typing, content is saved to `autosave/<uuid>.txt`
6. User's original file is **never touched** by auto-save

### Document State

Each tab maintains its own:
- **UUID**: Unique identifier for auto-save
- **File Path**: User's file (None for untitled documents)
- **Modified Flag**: Whether changes need to be saved to user file
- **Text Buffer**: GTK TextBuffer with content

### Crash-Safe Storage

1. Content is written to a temporary file (`.tmp`)
2. `fsync()` ensures data is flushed to disk
3. `os.replace()` atomically renames temp to target file

## Future Extensibility

The architecture allows for easy addition of:

- **Font settings**: Add to `state.json` and menu
- **Find/Replace**: Add search dialog with Ctrl+F
- **System tray**: Add GTK StatusIcon or AppIndicator
- **Auto-start**: Add to XDG autostart directory

## License

MIT License - see [debian/copyright](debian/copyright) for details.

## Contributing

Contributions are welcome! Please keep the codebase simple and focused on reliability.
