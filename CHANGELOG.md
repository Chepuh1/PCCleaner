# Changelog

## 0.11.1 — 2026-12-06

### Added
- **Startup manager** (File manager → Startup): programs started with Windows from the registry (current user, all users and 32-bit), the Startup folders and Microsoft Store startup tasks. Enable and disable them the same way Task Manager does — entries are not deleted, so everything is reversible. Shows publisher, icon, source and missing files.
- **Start PCCleaner with Windows** — minimized and without a disk scan, so automatic game mode works in the background.
- **Game mode**:
  - turns on automatically when a game from your list starts and restores settings after you quit;
  - per-game profiles: choose which tweaks to apply (power plan, Game Mode, visual effects, Power Throttling);
  - choose the graphics card for a game — useful on laptops with two GPUs (same setting as *Settings → Display → Graphics*, the previous value is restored when the game is removed);
  - **Find games**: games Windows already knows about and running programs;
  - hardware-accelerated GPU scheduling (HAGS) switch with the real state reported by the driver.
- Error log: `%APPDATA%\PCCleaner\logs\pccleaner.log` (errors in background tasks and window handlers are no longer lost). `--debug` for a detailed log.
- Command-line options `--minimized` and `--export-icon PATH`.
- 49 automated tests (`run_tests.bat`); the build script runs them before building.

### Changed
- **Faster start**: the window opens about twice as fast (0.86 s instead of 1.71 s on the author's PC). The app icon is no longer drawn pixel by pixel at every start.
- Release is now a **folder build** (`PCCleaner_x64_0.11.1.zip`): it starts instantly because nothing is unpacked to a temp folder on every launch. A single-file `PCCleaner_x64.exe` is still available.
- The `.exe` now has version information and is not compressed with UPX — fewer false antivirus alarms.
- Microsoft Store apps are read from the registry instead of PowerShell: the list loads 12× faster, and app names are shown in your Windows language.
- Lower CPU use of GPU monitoring and faster loading of program icons.
- Prefetch cleanup is off by default: clearing it slows down program launches.
- The app icon is shown in the window header.
- "GrapheneOS style" theme renamed to "Graphite".
- Code split into the `pcc` package (`engine`, `system`, `ui`) — easier to maintain and test.

### Fixed
- The memory gauge label no longer overflows the ring.
- Store "packages" of regular programs (WinRAR, OneDrive, Malwarebytes, game launchers), App Installer and Windows Security are locked in the uninstall list: they are removed by their own uninstallers.

## 0.11.0 — 2026-11-06

First public release.

- Cleanup: temp files, browser cache, Recycle Bin, whitelist, special files
- Performance: live CPU / GPU / RAM, memory cleanup, game mode
- File manager: uninstall programs and Store apps, one-click `.zip` backup of files and configs
- 5 themes and 2 languages (English / Russian), switched instantly without restart
- Windows 11 look: dark title bar, rounded corners, accent window border, app icon
- Enter and leave administrator mode from the app
- About page with feedback links and "Copy system info"
