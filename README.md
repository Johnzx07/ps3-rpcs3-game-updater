# PS3 RPCS3 Game Updater v2

[![Release](https://img.shields.io/github/v/release/Johnzx07/ps3-rpcs3-game-updater?display_name=tag)](https://github.com/Johnzx07/ps3-rpcs3-game-updater/releases)

**PS3 RPCS3 Game Updater** is a Windows app that finds, downloads, verifies, and hands off official PS3 title-update packages for games in an RPCS3 library. Version 2 replaces the original table-style app with a focused game-library interface and a safer RPCS3 install handoff.

It does not need a PlayStation account, modify game content, or bypass DRM. Use it only with games you legally own.

## Download

Download **`ps3-rpcs3-game-updater.exe`** from the [v2.0.5 release](https://github.com/Johnzx07/ps3-rpcs3-game-updater/releases/tag/v2.0.5), then double-click it. The build is self-contained; Windows may show a SmartScreen notice because this is an unsigned community application.

The release also includes `SHA256SUMS.txt`. The v2.0.5 executable SHA-256 is `c085b00e7248be61148edb1583206833649e8a365efe57dc87b3ab744c8cd1eb`.

## What is new in v2.0.5

- **SHA-1 trailer fix:** the check now hashes the package body without its last 32 bytes (the trailer holds the same SHA-1 plus 12 zero bytes), so a perfect file verifies with no warning. A mismatch now means the file may be damaged — delete it and download again. The v2.0.4 "stale Sony hash" explanation was wrong.

## What is new in v2.0.4

- **Version-suffix identity fix:** `_same_game_identity` strips a trailing number only when it matches the package version (111 = 01.11, 110 = 01.10, 102 = 01.02), so Dead Space 2 and Dead Space 3 stay different games.
- **Pending-filter engine:** only packages newer than the installed version are offered; already-installed versions are never re-downloaded.
- **Curated RPCS3 handoff:** only the completed batch is handed to RPCS3, in order, so old PKGs cannot leak into the install.
- **Download completeness first:** byte count is checked before the SHA-1 decision, so a short response is deleted and fails the batch.

## What is new in v2

- Compact cover-art game cards with clear update state and download progress.
- Search the local library by either a game title or title ID.
- Look up any exact nine-character title ID, including games not already in the library.
- Click a game or **Details** to open an information sidebar with installed version, available updates, sizes, downloads, and activity.
- Open the exact download folder for a game’s `.pkg` files.
- Confirmed RPCS3 handoff after downloading. The app keeps the package list in order and opens RPCS3’s native installer.
- Safe single-instance behavior: if RPCS3 is already open, the install is queued and launches automatically after it closes rather than creating a second-instance error.
- Packaged-launch protection so RPCS3 uses its own Microsoft Visual C++ runtime instead of the updater’s temporary runtime folder.

## How it works

1. **Choose RPCS3.** Open **Settings** and select the folder containing `rpcs3.exe`. The app scans `config\games.yml` and `dev_hdd0\game` to build your library.
2. **Find a game.** Use **Search library** for a local title or serial, or enter an exact serial such as `BLUS30675` under **Title ID** and choose **Check updates**.
3. **Review the sidebar.** Click a card or **Details**. The sidebar shows the game, every available update, package sizes, and download activity.
4. **Download in order.** Choose **Update** on a game or **Update all available**. The app checks the received byte count against both HTTP `Content-Length` and Sony’s declared package size. It then compares Sony’s SHA-1 when one is supplied. A short response is deleted and fails the batch. A complete response whose body hash differs is preserved and handed off with a **⚠ warning** meaning the file may be damaged — delete it and download again; the updater never calls that file SHA-1-verified. Sony's `sha1sum` is the SHA-1 of the package without its last 32 bytes, so the whole-file hash never matches.
5. **Open the files or install.** Use **Open download folder** to inspect the PKGs. After **every** package in the batch completes, choose **Yes** to open RPCS3’s installer. The app creates `RPCS3 Install Queues\<serial> <timestamp>` containing only this batch’s PKGs, numbered `0001_`, `0002_`, etc., and passes that queue to RPCS3. It does not pass the raw download folder, which could reintroduce older packages.
6. **Let RPCS3 finish the install.** If RPCS3 is already open, the updater waits for it to close and then starts one installer instance. In RPCS3’s **PKG Installation** dialog, review the ordered list and click **Install**. Then choose whether to enable **Precompile caches**. If it stays checked (RPCS3’s default), RPCS3 will boot the updated game after installation to build its PPU/SPU/LLVM caches—so expect a gameplay launch, not just a quiet installer exit. Uncheck it when you want only the update installed; the game will compile those caches on its next normal launch instead.

Downloaded packages are organized like this:

```text
PlayStation 3/
└── [TITLE-ID] Game Name/
    ├── update-01.pkg
    └── update-02.pkg
```

## v2 walkthrough

### Browse, search, and inspect updates

The new library view keeps games compact while the selected game’s update list and activity remain visible in the sidebar.

![V2 library with the game-details sidebar](docs/images/v2-library-sidebar.png)

### Inspect downloaded PKGs

The sidebar’s **Open download folder** button opens the per-game folder, so users can see the PKGs before installation.

![Downloaded package folder](docs/images/v2-package-folder.png)

### Confirm the RPCS3 handoff

The updater asks for confirmation after downloads complete. It never starts an install without that confirmation.

![Install confirmation](docs/images/v2-install-confirmation.png)

### Native RPCS3 review and install

RPCS3 owns the final review and install screens. A new RPCS3 session may briefly show its library scan before the package dialog is available.

![RPCS3 library scan while preparing the package flow](docs/images/v2-rpcs3-library-scan.png)

After confirmation in RPCS3, it reports the completed package installation.

![RPCS3 package installation success](docs/images/v2-rpcs3-install-success.png)

## Run from source

```powershell
git clone https://github.com/Johnzx07/ps3-rpcs3-game-updater.git
cd ps3-rpcs3-game-updater
python -m pip install -r requirements.txt
python gui_app.py
```

`Start PS3 RPCS3 Game Updater.bat` prefers the packaged executable and falls back to the source interface.

## Build v2

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm ps3-rpcs3-game-updater.spec
```

The executable is written to `dist\ps3-rpcs3-game-updater.exe`. See [BUILD_EXE.md](BUILD_EXE.md) for build checks.

## Security and update sources

The app uses Sony’s public PS3 update metadata and package endpoints. It validates the **download’s completeness first**, then compares the resulting file’s SHA-1 (without its last 32 bytes) with Sony’s listing when available. A matching hash is reported as verified. A mismatch is reported as `WARNING: checksum does not match Sony's listing`; the complete PKG is still handed off, but the file may be damaged, so delete it and download again. A truncated PKG is never promoted to that handoff state. Sony’s legacy endpoint certificate behavior is documented in [SECURITY.md](SECURITY.md).

## Test the delivered source

```powershell
python -m pytest tests/ -q
python tests/test_bugs.py
python tests/test_v203.py
```

`tests/conftest.py` excludes the two legacy scripts from pytest collection because they execute and call `sys.exit()` at import. They still run directly and must remain green. `tests/test_regressions.py` is the normal pytest suite for the audited bugs.

## Feedback & Support

Found a bug, hit a snag, or want a feature? I want to know — that feedback is what shapes the next build.

- **Report an issue** — open a [GitHub issue](https://github.com/Johnzx07/ps3-rpcs3-game-updater/issues) with the game's title ID, what you expected, and what happened. Include an error screenshot if you have one.
- **Quick help / community** — join the [NGP "Bench" Discord](#) and ask in the help channel.
- **Guides** — walkthroughs on [The New Game+ (YouTube)](#).

The app never touches game files beyond the per-game package folder, and it uses only Sony's public update metadata — see [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
