# RPCS3 updater v2.0.4 — DELIVERY HANDOFF — COMPLETED 2026-12-27 02:07 EST (identity-fix)

## COMPLETED — identity-fix EXE, real library: 8 of 47

**Authority:** owner's **Resume** job finished locally. Do not commit, push, publish a GitHub release, or upload the EXE — still owner's separate decision.

**Authoritative repo:** `repo root`

**Deliverable (current, 2026-12-27 02:07 build):** `dist/ps3-rpcs3-game-updater.exe`
- **39,638,535 bytes**
- **SHA-256 `e53586072b104bcfd12c0c9884225cf138d6566f6fc0b207da9f2ae4e849bfdc`**
- PE version **2.0.4.0**; PyInstaller 6.22.3 / Python 3.11.15 build exited 0 with a fresh scratch workpath.
- Previous candidate preserved as `dist/ps3-rpcs3-game-updater-v2.0.4-pre-identity-fix-backup-2026-12-27.exe` (`a621ae90…`, 39,637,105 bytes).

**Identity fix (2026-12-27):** `_same_game_identity` in `updater/engine.py` now strips trailing version digits before comparing titles. Sony's `"The Last of Us 111"` matches installed `"The Last of Us"` (BCUS98174, **01.11** already installed) — previously it failed the `installed != published` gate and showed a phantom update. Same fix covers `"Assassins Creed 110"` vs `"Assassin's Creed 1.10"` and the raw SFO title `"The Last of Us™ 1.11"`. Tests: `test_same_game_identity_strips_sony_version_suffix` and `test_classify_pkgs_drops_equal_last_of_us_version_when_identity_matches` (both fail on the old code).

**Real-library relaunch (same `e5358607…` EXE, 2026-12-27 02:08):**
- Header: `RPCS3 root`; **47 games • 8 need updates**; footer `Done — 8 of 47 game(s) have updates available.` (8 is the pending-filtered count after the engine + identity fixes; the old raw count was 28, then 9.)
- **BLUS30089 — Assassin's Creed 1.10 — Up to date** (Installed 01.10, Update disabled / Check-updates state).
- **BCUS98174 — The Last of Us — Up to date** (Installed 01.11). **Update all available** was NOT pressed.

## Why this candidate is different
- Root SFO now supplies installed `APP_VER=01.10` / `01.11`; equal/older Sony packages are filtered out of tiles, filters, details, Update All, and the actual download list.
- Sony's package name `Assassins Creed 110` controls the **destination folder**; TMDB's shorter `Assassins Creed` remains only the display name.
- The header counter refreshes from the same filtered updates as the footer.
- Regression proof: **30 passed** (pytest); legacy **13/13** and **7/7**.

## Remaining limitation / owner's choice
This run proves **install-only 01.00 → 01.10 with no game boot** (isolated workspace, `ISOLATED_END_TO_END=PASS`). It does not prove PPU/SPU/LLVM cache compilation or gameplay. Next step is owner's: repeat with **Precompile caches checked** (game boots, caches build), or leave unchecked and let the first normal launch build them.

---

## Historical audit below (supersedes audit below where it conflicts)
 below (supersedes audit below where it conflicts)

## Objective / authority
user wants the local updater audited for genuine bugs, minimally fixed, and proven through the real path: **RPCS3 library scan → Sony metadata → complete PKG download → curated RPCS3 install queue → RPCS3 review/install**. Do not upload/publish the GitHub release or modify user’s runtime RPCS3 configuration. Local source and the rebuilt EXE are the deliverables.

## Authoritative files / runtime
- Repo: `repo root` (not the extracted drive copy copy).
- Python: `Hermes venv python` (3.11.15); PyInstaller 6.22.3.
- Source changes: `gui_app.py`, `ps3_rpcs3_game_updater.py`, `updater/scanner.py`, `updater/downloader.py`, `updater/__init__.py`, `version_info.txt`.
- Tests: `tests/test_regressions.py` (17 pytest tests), `tests/conftest.py` (prevents legacy script collection), `tools/rpcs3_e2e.py` (isolated real-RPCS3 harness).
- Release: `dist/ps3-rpcs3-game-updater.exe`, v2.0.4, SHA-256 `d30e82a3ed74b425f1f171c75f261f12b321c538e44c776192567b7e51c74958`. Old EXE preserved as `dist/ps3-rpcs3-game-updater-v2.0.3-backup-2026-12-26.exe`.

## Confirmed bugs and fixes
1. Truncated CDN response + SHA-1 mismatch was renamed to final PKG and returned `ok=True`. Now byte count is checked first; short `.part` is deleted and batch fails.
2. Complete PKG with stale Sony SHA-1 must **not** be rejected or called verified. It is retained as a complete handoff candidate with `WARNING: RPCS3 must validate the signature`. Existing same-size mismatch follows the same path and is not silently skipped as verified.
3. `fetch_updates` deduped by version+hash, dropping distinct same-version PKGs; now dedupes by URL and reads DRM-free `tag sha1`. HTTP 503 is an error, not “up to date.”
4. Batch downloader ignored planned DRM-free filename; planned `dest_name` is now honored in all download callers.
5. Scanner only accepted `SFB\0` and read nonstandard `SERIAL`; real RPCS3 files are `\0PSF`. Added bounded PSF parser, `TITLE_ID` priority, and SFO-title precedence over path-derived games.yml names. Real library now has real titles, no blanks.
6. GUI offered RPCS3 after any successful item and silently dropped missing files. Now every item must be complete; partial batches never launch the installer.
7. Raw download folder was passed to RPCS3, so old PKGs could be installed again. `_prepare_rpcs3_handoff` now creates a sibling `RPCS3 Install Queues` folder containing only the completed batch, hard-linked (copy fallback), numbered in order.
8. RPCS3’s default **Precompile caches** checkbox causes a second phase: install, then boot the updated game to compile caches. The confirmation now explicitly tells user to uncheck it for install-only; leaving it checked is a deliberate cache-building run.

## Verification already completed
- `python -m pytest tests/ -q`: **17 passed**.
- Direct `python tests/test_bugs.py`: **13/13**; `python tests/test_v203.py`: **7/7**.
- Real Sony BLUS30089 PKG: 25,530,528 bytes, magic `\x7fPKG`; actual SHA-1 `c667f9f5…`, Sony listing `19c81455…`. First download warns; second run reuses without network and still warns.
- Real RPCS3 accepted the file and installed it: log says `Successfully installed … version=01.10`; resulting SFO is `Assassin's Creed 1.10`, `APP_VER=01.10`, `VERSION=01.01`.
- Folder form is valid for multi-PKG batches: RPCS3 source recursively expands it. The earlier unwanted gameplay launch was the **precompile** phase, not evidence that folder input is unsupported.
- Packaged EXE opens visibly as v2.0.4 with the real library and icons. Embedded FileVersion/ProductVersion = 2.0.4.0.

## Current isolated test workspace
`isolated test workspace`
- `RPCS3/`: same runtime through hard links, but independent `dev_hdd0`, `config`, `GuiConfigs`, logs and caches.
- Its BLUS30089 SFO is deliberately reset to base `01.00`; its EBOOT/art are the known-good 01.10 reference files. This makes the next install prove replacement, not just a label change.
- Raw download folder contains the real PKG plus `old-previous-download.pkg` (same bytes). A correct queue contains only `0001_UP0001-...pkg`.
- Temporary updater config is `app-data folder\ps3-rpcs3-game-updater\config.ini`, pointing to this rig. Original legacy config `app-data folder\legacy updater\config.ini` is backed up and unchanged.

## Next actions (in order)
1. In the running packaged updater, select BLUS30089 and press its **Update** button. It should reuse the real PKG, show the stale-hash warning, then offer RPCS3.
2. Accept the prompt. Confirm the launched RPCS3 command points to `RPCS3 Install Queues`, not the raw download folder.
3. In RPCS3’s **PKG Installation** dialog, verify exactly one row (`0001_...pkg`), then uncheck **Precompile caches** and the optional shortcut boxes. Click **Install**.
4. Wait for RPCS3’s success/main-window state. Confirm there is no `FPS: … Assassin's Creed 1.10` game window and no cache-precompile boot.
5. Run `python tools/rpcs3_e2e.py verify`. It checks installed SFO, hashes against the known-good 01.10 reference, log contents, absence of `old-previous-download.pkg`, unchanged real RPCS3 root game files, and restores the updater config by moving the temporary file into the evidence folder.
6. Relaunch the packaged updater against the restored real config, save final screenshots, update CHANGELOG/README/SHA256SUMS/HANDOFF, and report the exact root causes and the one remaining user choice: precompile now or on first normal play.

## Failed approaches / guard constraints
- Do not use PyInstaller `--clean` with the repo’s existing `build/` tree: delete-guard correctly refused to remove shared `build/.../localpycs`. The successful build used a fresh `TMPDIR` workpath and wrote only `dist`.
- Do not “fix” the stale-hash case by returning `ok=False` for every mismatch; the live Sony PKG proved that would block a valid update.
- Do not pass the raw download folder to RPCS3; it recursively installs every PKG there.
- Do not click RPCS3’s final **Install** until the queue and precompile setting have been visually checked.

