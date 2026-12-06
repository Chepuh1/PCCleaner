<div align="center">

<img src="docs/icon.png" width="72" alt="">

# PCCleaner

**A free, lightweight Windows cleanup and maintenance tool**

Cleanup • Performance • Game mode • Uninstaller • Startup • Backup — in one small app

[Download](https://github.com/Chepuh1/PCCleaner/releases/latest) · [Русская версия](README.ru.md) · [What's new](CHANGELOG.md)

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

<img src="docs/screenshots/en_main.png" width="760" alt="PCCleaner main window">

</div>

## Features

**🧹 Cleanup**
- User and Windows temporary files, Prefetch, thumbnail and icon cache, crash dumps
- Google Chrome and Microsoft Edge cache, Recycle Bin
- Fast parallel scan with a live chart of what takes up space
- **Whitelist**: files and folders that are never deleted
- **Special files**: manually pick hidden, system, read-only and protected files

**⚡ Performance**
- Live CPU, GPU and RAM load
- Free up RAM by trimming user programs' working sets. Windows processes, antivirus and anti-cheat are left alone.
- **Game mode**: Ultimate Performance power plan, Windows Game Mode, fewer visual effects. One more click restores everything.
  - **Turns on by itself** when a game from your list starts, and restores settings after you quit
  - **Per-game profiles**: pick which tweaks to apply for each game
  - **Graphics card per game** — run games on the powerful GPU of a laptop with two graphics cards
  - **Find games** that Windows already knows about, or add any `.exe`
  - **Hardware-accelerated GPU scheduling** on/off, with the real state from the driver

**📁 File manager**
- **Programs**: uninstall programs, games and Microsoft Store apps, with silent uninstall where supported
- **Startup**: everything that starts with Windows — registry (incl. 32-bit), Startup folders and Store apps. Turn items off and on like Task Manager does: nothing is deleted. Optionally start PCCleaner with Windows, minimized.
- **Backup**: pack files and configs into a `.zip` in one click, with your own folder and archive name (`{date}`, `{time}`, `{pc}`)

**🎨 Look & feel**
- 5 themes: Classic, Graphite, Nord, Light, Graphite & Amber
- 2 languages: English and Russian
- Themes and languages switch instantly, with no restart
- Native Windows 11 look: dark title bar in the theme color, rounded corners, accent window border

## Screenshots

| Performance and game mode | Startup |
|---|---|
| <img src="docs/screenshots/en_perf.png" width="400"> | <img src="docs/screenshots/en_startup.png" width="400"> |

| About | Themes |
|---|---|
| <img src="docs/screenshots/en_about.png" width="400"> | <img src="docs/screenshots/en_themes.png" width="400"> |

## Download & run

From [Releases](https://github.com/Chepuh1/PCCleaner/releases/latest) download one of:

- **`PCCleaner_x64_<version>.zip`** — recommended. Extract it anywhere and run `PCCleaner.exe`. Starts almost instantly.
- **`PCCleaner_x64.exe`** — a single file, no extraction needed. Starts 1–2 seconds slower because it unpacks itself to a temp folder on every launch.

No installation needed. Some actions (Windows temp files, Prefetch, deep memory cleanup, force-deleting protected files, startup entries for all users, hardware GPU scheduling) need administrator rights — use the **Administrator rights** button in the app.

> **Windows SmartScreen / antivirus warning.** The `.exe` isn't code-signed, so Windows may show "Windows protected your PC". Click **More info → Run anyway**. Some antivirus programs also flag apps packed with PyInstaller by mistake. If you'd rather not trust the binary, run from source or build it yourself (see below).

## Run from source

```bash
git clone https://github.com/Chepuh1/PCCleaner.git
cd PCCleaner
pip install -r requirements.txt   # Pillow, for smooth anti-aliased graphics
python cleaner.py
```

Options: `--minimized` (start minimized, as used by "Start with Windows"), `--debug` (detailed log), `--keep-ide` (don't detach from the console / IDE).

## Build the .exe

Run `build_exe_x64.bat` (requires 64-bit Python, installed with `py install 3-64`). The script:
- creates a `.venv64` environment and installs PyInstaller and Pillow
- runs the automated tests and stops if any of them fail
- builds `dist\PCCleaner\PCCleaner.exe` (folder build) and the archive `dist\PCCleaner_x64_<version>.zip`

`build_exe_x64.bat onefile` builds a single `dist\PCCleaner_x64.exe` instead.

## Tests

```bash
python -m unittest discover -s tests -v   # or run_tests.bat
```

The tests cover the cleanup engine (system folder protection, whitelist, scanning and deleting in temp folders), game profiles and automatic game mode, graphics card settings, startup entries and icons. They don't touch your settings or Windows configuration.

## Project structure

```
cleaner.py          entry point
pcc/
  engine/           cleanup: categories, whitelist, system protection, scan, delete, backup
  system/           game mode, games and GPUs, monitoring, memory, programs, startup
  ui/               tkinter interface: theme, widgets, windows; ui/pages — tabs of the main window
tests/              automated tests (unittest)
tools/              build helpers
```

## Settings & data

Settings (theme, language, whitelist, backup list, game profiles) are stored in `%APPDATA%\PCCleaner\state.json`, the error log in `%APPDATA%\PCCleaner\logs\`. Game mode, graphics card and startup changes use standard Windows settings and can be reverted from the app. The app doesn't send any data anywhere.

## Feedback

Found a bug or have an idea? [Open an issue](https://github.com/Chepuh1/PCCleaner/issues) or write to me:
- Telegram: [@vitaliydyadya](https://t.me/vitaliydyadya)
- Instagram: [@cheeb15](https://www.instagram.com/cheeb15/)
- E-mail: dimaborovkov68@gmail.com

When reporting a bug, the **About → Copy system info** button copies your app, Windows and Python versions. Attaching `%APPDATA%\PCCleaner\logs\pccleaner.log` helps too.

## License

[MIT](LICENSE). Use the program at your own risk: deleted files cannot be restored.
