"""Regression tests for real updater defects found in the v2.0.3 audit.

These are pytest tests. The older test_bugs.py/test_v203.py files are standalone
bug-hunt scripts and must be run directly, not collected as pytest modules.
"""
from __future__ import annotations

import hashlib
import struct
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import gui_app
import ps3_rpcs3_game_updater as core
from updater import downloader, scanner
from updater import engine as engine_module
from updater.models import GameInfo, UpdateInfo


class FakeResponse:
    def __init__(self, body: bytes, *, declared_size: int | None = None,
                 status_code: int = 200, text: str | None = None):
        self.body = body
        self.content = body
        self.status_code = status_code
        self.text = body.decode("utf-8", "replace") if text is None else text
        total = len(body) if declared_size is None else declared_size
        self.headers = {"Content-Length": str(total)}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise core.requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size=1):
        for offset in range(0, len(self.body), chunk_size):
            yield self.body[offset:offset + chunk_size]


def package(url: str, body: bytes, *, sha1: str = "", drm_free: bool = False) -> dict:
    return {
        "url": url,
        "version": "01.00",
        "size": len(body),
        "sha1": sha1,
        "drm_free": drm_free,
    }


def pkg_bytes(content: bytes) -> bytes:
    """Package-like bytes: content + SHA-1(content) (20 bytes) + 12 zero bytes.

    Sony's sha1sum is the SHA-1 of ``content`` only — the trailer holds
    that same SHA-1 plus 12 zero bytes, so the whole-file hash never
    matches Sony's listing.
    """
    return content + bytes.fromhex(hashlib.sha1(content).hexdigest()) + b"\x00" * 12


def write_sfo(path: Path, *, title: str, title_id: str) -> None:
    """Write a canonical PS3 PARAM.SFO with standard TITLE/TITLE_ID keys."""
    base = 0x80
    stride = 46
    entries = [("TITLE", title), ("TITLE_ID", title_id)]
    data_start = base + stride * len(entries)
    table = bytearray()
    strings = bytearray()
    for key, value in entries:
        raw = value.encode("utf-8") + b"\x00"
        table += key.encode("ascii") + b"\x00" * (16 - len(key))
        table += struct.pack("<H", 0x04) + b"\x00\x00"
        table += struct.pack("<III", 0, data_start + len(strings), len(raw))
        table += b"\x00" * (stride - len(table) % stride)
        strings += raw
    header = struct.pack(
        "<7I", int.from_bytes(b"SFB\x00", "little"), 0x00020001,
        base, data_start, len(entries), stride, len(strings),
    ) + struct.pack("<I", base)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(header) + bytes(base - 32) + bytes(table) + bytes(strings))


def test_truncated_response_is_never_promoted_when_sony_hash_exists(tmp_path, monkeypatch):
    content = b"P" * 8192
    full = pkg_bytes(content)
    short = full[:4096]
    expected_sha1 = hashlib.sha1(content).hexdigest()
    pkg = package("https://cdn.example/update.pkg", full, sha1=expected_sha1)
    response = FakeResponse(short, declared_size=len(full))
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: response)

    path, ok, message = core.download_pkg(pkg, tmp_path)

    final = tmp_path / "update.pkg"
    assert not ok, message
    assert "incomplete" in message.lower()
    assert not final.exists(), "the truncated response was renamed into a final PKG"
    assert not Path(str(final) + ".part").exists()
    assert path == str(final)


def test_complete_body_with_wrong_sony_hash_is_handed_off_with_warning(tmp_path, monkeypatch):
    content = b"complete response, but Sony's listed hash is stale"
    body = pkg_bytes(content)
    pkg = package(
        "https://cdn.example/update.pkg", body,
        sha1=hashlib.sha1(b"different complete package").hexdigest(),
    )
    monkeypatch.setattr(
        core.requests, "get",
        lambda *a, **k: FakeResponse(body, declared_size=len(body)),
    )

    path, ok, message = core.download_pkg(pkg, tmp_path)

    final = tmp_path / "update.pkg"
    assert ok, "a complete PKG must remain installable for RPCS3's signature review"
    assert "WARNING:" in message
    assert "checksum does not match" in message
    assert "may be damaged" in message, "the GUI must not call this hash-verified"
    assert path == str(final)
    assert final.read_bytes() == body, "the complete evidence file should become the handoff PKG"


def test_existing_file_with_wrong_sony_hash_is_reused_only_with_warning(tmp_path, monkeypatch):
    content = b"wrong bytes already on disk"
    body = pkg_bytes(content)
    final = tmp_path / "update.pkg"
    final.write_bytes(body)
    pkg = package(
        "https://cdn.example/update.pkg", body,
        sha1=hashlib.sha1(b"expected package bytes").hexdigest(),
    )
    monkeypatch.setattr(
        core.requests, "get",
        lambda *a, **k: pytest.fail("an existing complete-size file should be reused with a warning"),
    )

    path, ok, message = core.download_pkg(pkg, tmp_path)

    assert ok, "the existing file is a complete RPCS3-review candidate, not a verified PKG"
    assert path == str(final)
    assert final.read_bytes() == body
    assert "already present" in message
    assert "WARNING:" in message
    assert "checksum does not match" in message
    assert "may be damaged" in message


def test_fetch_updates_dedupes_by_url_without_dropping_same_version_packages(monkeypatch):
    xml = b"""<titlepatch titleid='BCUS98148'>
      <package version='01.00' size='100' url='https://cdn.example/first.pkg' sha1sum='' />
      <package version='01.00' size='200' url='https://cdn.example/second.pkg' sha1sum='' />
      <package version='01.00' size='100' url='https://cdn.example/first.pkg' sha1sum='' />
    </titlepatch>"""
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: FakeResponse(xml))

    _, packages = core.fetch_updates("BCUS98148")

    assert [p["url"] for p in packages] == [
        "https://cdn.example/first.pkg",
        "https://cdn.example/second.pkg",
    ]


def test_fetch_updates_reads_drm_free_tag_sha1(monkeypatch):
    digest = "a" * 40
    xml = f"""<titlepatch titleid='BCUS98148'>
      <tag sha1='{digest}'>
        <url version='01.00' size='100'>https://cdn.example/drm-free.pkg</url>
      </tag>
    </titlepatch>""".encode()
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: FakeResponse(xml))

    _, packages = core.fetch_updates("BCUS98148")

    assert len(packages) == 1
    assert packages[0]["sha1"] == digest
    assert packages[0]["drm_free"] is True


def test_psn_server_error_is_not_reported_as_no_updates(monkeypatch):
    response = FakeResponse(b"Service unavailable", status_code=503, text="Service unavailable")
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: response)

    with pytest.raises(ValueError, match="503"):
        core.fetch_updates("BCUS98148")


def test_batch_download_honors_the_planned_drm_free_filename(tmp_path, monkeypatch):
    content = b"drm-free package bytes"
    body = pkg_bytes(content)
    url = "https://cdn.example/UP9000-BCUS98148_0-UPDATE.pkg"
    pkg = package(url, body, sha1=hashlib.sha1(content).hexdigest(), drm_free=True)
    planned = core.plan_downloads("God of War III", "BCUS98148", [pkg], tmp_path)[0][1]
    assert planned.name.startswith("DRM-Free ")
    monkeypatch.setattr(
        core.requests, "get",
        lambda *a, **k: FakeResponse(body, declared_size=len(body)),
    )

    results = downloader.download_batch([(pkg, planned)])

    assert results[0][1], results[0][2]
    assert Path(results[0][0]) == planned
    assert planned.read_bytes() == body
    assert not (planned.parent / "UP9000-BCUS98148_0-UPDATE.pkg").exists()


def test_standard_title_id_sfo_overrides_content_id_folder(tmp_path):
    games_root = tmp_path / "dev_hdd0" / "game"
    game_dir = games_root / "BCUS98174GDAI32"
    write_sfo(
        game_dir / "PS3_GAME" / "PARAM.SFO",
        title="God of War III", title_id="BCUS98148",
    )

    found = scanner.scan_games_root(str(games_root))

    assert len(found) == 1
    assert found[0].serial == "BCUS98148", "the standard SFO TITLE_ID was ignored"
    assert found[0].title == "God of War III"


def write_psf(path: Path, entries) -> None:
    """Write the \\0PSF layout used by RPCS3's dev_hdd0/game/PARAM.SFO."""
    key_table = 20 + 16 * len(entries)
    key_blob = bytearray()
    key_offsets = {}
    for key, _fmt, _value in entries:
        key_offsets[key] = len(key_blob)
        key_blob += key.encode("ascii") + b"\x00"
    data_table = key_table + ((len(key_blob) + 3) // 4) * 4
    index = bytearray()
    data_blob = bytearray()
    for key, fmt, value in entries:
        if fmt == 0x0404:
            raw = struct.pack("<I", int(value))
            max_len = 4
        else:
            raw = value.encode("utf-8") + b"\x00"
            max_len = 128 if key == "TITLE" else (16 if key == "TITLE_ID" else len(raw))
        data_offset = len(data_blob)
        index += struct.pack(
            "<HHIII", key_offsets[key], fmt, len(raw), max_len, data_offset,
        )
        data_blob += raw + b"\x00" * (max_len - len(raw))
    header = struct.pack(
        "<5I", int.from_bytes(b"\x00PSF", "little"), 0x00000101,
        key_table, data_table, len(entries),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        header + bytes(index) + bytes(key_blob)
        + bytes(data_table - key_table - len(key_blob)) + bytes(data_blob)
    )


def test_rpcs3_psf_param_sfo_supplies_title_and_title_id(tmp_path):
    games_root = tmp_path / "dev_hdd0" / "game"
    game_dir = games_root / "BCUS98174GDAI32"
    write_psf(game_dir / "PARAM.SFO", [
        ("TITLE", 0x0204, "Resistance 3"),
        ("TITLE_ID", 0x0204, "BCUS98176"),
        ("PARENTAL_LEVEL", 0x0404, 9),
        ("CATEGORY", 0x0204, "GD"),
    ])

    strings = scanner.read_sfo_strings(str(game_dir / "PARAM.SFO"))
    found = scanner.scan_games_root(str(games_root))

    assert strings["TITLE"] == "Resistance 3"
    assert strings["TITLE_ID"] == "BCUS98176"
    assert len(found) == 1
    assert found[0].serial == "BCUS98176"
    assert found[0].title == "Resistance 3"


def test_library_prefers_sfo_title_over_path_derived_yml_name(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "games.yml").write_text(
        "game:\n  BCUS98176: H:/PS3 GAMES/BCUS98176-[Resistance 3]/\n",
        encoding="utf-8",
    )
    game_dir = tmp_path / "dev_hdd0" / "game" / "BCUS98176"
    write_psf(game_dir / "PARAM.SFO", [
        ("TITLE", 0x0204, "Resistance 3"),
        ("TITLE_ID", 0x0204, "BCUS98176"),
        ("CATEGORY", 0x0204, "GD"),
    ])

    library = scanner.build_library(str(tmp_path))

    assert len(library) == 1
    assert library[0].title == "Resistance 3"


class ImmediateRoot:
    def after(self, _delay, callback):
        callback()


class DownloadEventHarness:
    def __init__(self, serial: str):
        self.downloading = {serial: {}}
        self.root = ImmediateRoot()
        self.offers = []

    def _log(self, _line):
        pass

    def _set_status(self, _text):
        pass

    def _refresh_tile(self, _serial):
        pass

    def _pump_downloads(self):
        pass

    def _offer_rpcs3_install(self, serial, paths, _results=None):
        self.offers.append((serial, paths))


def finish_event(serial: str, results):
    return {
        "serial": serial,
        "title": "God of War III",
        "results": results,
        "cancelled": False,
    }


def test_partially_failed_batch_never_offers_rpcs3_install(tmp_path):
    serial = "BCUS98148"
    good = tmp_path / "good.pkg"
    good.write_bytes(b"good")
    missing = tmp_path / "missing.pkg"
    harness = DownloadEventHarness(serial)

    gui_app.PS3RPCS3GameUpdaterApp._on_download_finished(
        harness,
        finish_event(serial, [(str(good), True, "ok"), (str(missing), False, "incomplete")]),
    )

    assert harness.offers == [], "RPCS3 was offered a partial package set as if it were complete"


def test_fully_successful_batch_still_offers_rpcs3_install(tmp_path):
    serial = "BCUS98148"
    first = tmp_path / "first.pkg"
    second = tmp_path / "second.pkg"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    harness = DownloadEventHarness(serial)
    results = [(str(first), True, "ok"), (str(second), True, "ok")]

    gui_app.PS3RPCS3GameUpdaterApp._on_download_finished(
        harness, finish_event(serial, results),
    )

    assert harness.offers == [(serial, [str(first), str(second)])]


def test_install_offer_refuses_to_drop_a_missing_package(tmp_path, monkeypatch):
    serial = "BCUS98148"
    good = tmp_path / "good.pkg"
    good.write_bytes(b"good")
    missing = tmp_path / "missing.pkg"
    installs = []
    warnings = []
    harness = DownloadEventHarness(serial)
    harness._download_folder_for = lambda _serial, _paths: tmp_path
    harness._install_in_rpcs3 = lambda _serial, paths: installs.append(paths)
    monkeypatch.setattr(gui_app.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(gui_app.messagebox, "showwarning", lambda *a, **k: warnings.append(a))

    gui_app.PS3RPCS3GameUpdaterApp._offer_rpcs3_install(
        harness, serial, [str(good), str(missing)],
    )

    assert installs == [], "the install command silently discarded the missing PKG"
    assert warnings, "the user should be told that the package set is incomplete"


def test_hash_mismatch_handoff_prompt_requires_rpcs3_validation(tmp_path, monkeypatch):
    serial = "BLUS30089"
    pkg = tmp_path / "real-stale-hash.pkg"
    pkg.write_bytes(b"complete Sony PKG bytes")
    harness = DownloadEventHarness(serial)
    harness._download_folder_for = lambda _serial, _paths: tmp_path
    installs = []
    harness._install_in_rpcs3 = lambda _serial, paths: installs.append(paths)
    prompts = []
    monkeypatch.setattr(
        gui_app.messagebox, "askyesno",
        lambda *args, **kwargs: prompts.append(args[1]) or True,
    )
    result = [(
        str(pkg), True,
        "complete download — WARNING: checksum does not match Sony's listing; the file may be damaged — delete it and download again",
    )]

    gui_app.PS3RPCS3GameUpdaterApp._offer_rpcs3_install(
        harness, serial, [str(pkg)], result,
    )

    assert installs == [[str(pkg)]]
    assert len(prompts) == 1
    assert "checksum does not match" in prompts[0]
    assert "may be damaged" in prompts[0]


def test_rpcs3_handoff_queue_excludes_old_pkgs_and_preserves_order(tmp_path, monkeypatch):
    serial = "BCUS98148"
    base = tmp_path / "downloads"
    raw_folder = base / "PlayStation 3" / "[BCUS98148] God of War III"
    raw_folder.mkdir(parents=True)
    old = raw_folder / "old.pkg"
    first = raw_folder / "01.02.pkg"
    second = raw_folder / "01.10.pkg"
    old.write_bytes(b"old package must not be handed off")
    first.write_bytes(b"first package")
    second.write_bytes(b"second package")
    rpcs3_dir = tmp_path / "rpcs3"
    rpcs3_dir.mkdir()
    rpcs3_exe = rpcs3_dir / "rpcs3.exe"
    rpcs3_exe.write_bytes(b"test executable")

    harness = DownloadEventHarness(serial)
    harness.engine = SimpleNamespace(downloads_dir=str(base), rpcs3_dir=str(rpcs3_dir))
    harness._download_folder_for = lambda _serial, _paths: raw_folder
    harness._prepare_rpcs3_handoff = (
        lambda serial, paths: gui_app.PS3RPCS3GameUpdaterApp._prepare_rpcs3_handoff(
            harness, serial, paths,
        )
    )
    monkeypatch.setattr(
        gui_app.os, "link",
        lambda *args: (_ for _ in ()).throw(OSError("hard links unavailable in this test")),
    )
    calls = []
    monkeypatch.setattr(
        gui_app.subprocess, "Popen",
        lambda args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(),
    )

    gui_app.PS3RPCS3GameUpdaterApp._launch_rpcs3_package_installer(
        harness, serial, [str(first), str(second)], rpcs3_exe,
    )

    assert len(calls) == 1
    args, _kwargs = calls[0]
    assert args[:2] == [str(rpcs3_exe), "--installpkg"]
    queue_dir = Path(args[2])
    assert queue_dir.parent == base / "RPCS3 Install Queues"
    assert queue_dir != raw_folder
    assert sorted(p.name for p in queue_dir.iterdir()) == [
        "0001_01.02.pkg", "0002_01.10.pkg",
    ]
    assert (queue_dir / "0001_01.02.pkg").read_bytes() == first.read_bytes()
    assert (queue_dir / "0002_01.10.pkg").read_bytes() == second.read_bytes()
    assert not (queue_dir / "old.pkg").exists()


def test_rpcs3_prompt_explains_precompile_causes_a_game_boot(tmp_path, monkeypatch):
    serial = "BLUS30089"
    pkg = tmp_path / "update.pkg"
    pkg.write_bytes(b"complete package")
    harness = DownloadEventHarness(serial)
    harness._download_folder_for = lambda _serial, _paths: tmp_path
    harness._install_in_rpcs3 = lambda _serial, _paths: None
    prompts = []
    monkeypatch.setattr(
        gui_app.messagebox, "askyesno",
        lambda *args, **kwargs: prompts.append(args[1]) or True,
    )

    gui_app.PS3RPCS3GameUpdaterApp._offer_rpcs3_install(
        harness, serial, [str(pkg)], [(str(pkg), True, "ok — size and SHA-1 verified")],
    )

    assert len(prompts) == 1
    assert "Precompile caches" in prompts[0]
    assert "uncheck" in prompts[0]
    assert "boot the updated game" in prompts[0]


def test_skipped_existing_valid_package_reports_completed_progress(tmp_path, monkeypatch):
    content = b"already downloaded package"
    body = pkg_bytes(content)
    final = tmp_path / "update.pkg"
    final.write_bytes(body)
    pkg = package(
        "https://cdn.example/update.pkg", body,
        sha1=hashlib.sha1(content).hexdigest(),
    )
    progress = []
    monkeypatch.setattr(
        core.requests, "get",
        lambda *a, **k: pytest.fail("a valid existing package should not be downloaded again"),
    )

    _path, ok, _message = core.download_pkg(
        pkg, tmp_path, progress_cb=lambda done, total: progress.append((done, total)),
    )

    assert ok
    assert _message.startswith("already present")
    assert progress == [(len(body), len(body))], "the GUI cannot account for a skipped package"


def test_rpcs3_root_app_ver_supplies_installed_update_version(tmp_path):
    games_root = tmp_path / "dev_hdd0" / "game"
    game_dir = games_root / "BLUS30089"
    write_psf(game_dir / "PARAM.SFO", [
        ("TITLE", 0x0204, "Assassin's Creed 1.10"),
        ("TITLE_ID", 0x0204, "BLUS30089"),
        ("APP_VER", 0x0204, "01.10"),
        ("VERSION", 0x0204, "01.01"),
        ("CATEGORY", 0x0204, "GD"),
    ])

    found = scanner.scan_games_root(str(games_root))

    assert len(found) == 1
    assert found[0].title == "Assassin's Creed 1.10"
    assert found[0].version == "01.10", (
        "RPCS3 stores the installed update in root APP_VER, not only in a version-named subfolder"
    )


class CountLabel(gui_app.tk.Label):
    def __init__(self):
        self.text = ""

    def configure(self, cnf=None, **kwargs):
        if cnf:
            self.text = cnf.get("text", self.text)
        self.text = kwargs.get("text", self.text)


class UpdatesFoundHarness(gui_app.PS3RPCS3GameUpdaterApp):
    def __init__(self, game, updates):
        serial = game.serial
        # The engine stores the already-classified pending list; the harness
        # simulates that by filtering here, exactly as _store_lookup_result does.
        self.engine = SimpleNamespace(
            library=[game], updates={serial: gui_app._pending_updates(game, updates)}, art={},
        )
        self.lookup_state = {}
        self.tiles = {}
        self._photos = {}
        self.count_label = CountLabel()

    def _refresh_tile(self, serial):
        pass

    def _log(self, line):
        pass


def _run_updates_found(game, updates):
    harness = UpdatesFoundHarness(game, updates)
    gui_app.PS3RPCS3GameUpdaterApp._on_updates_found(harness, {"serial": game.serial})
    return harness


def test_updates_found_drops_sony_package_already_installed(tmp_path):
    serial = "BLUS30089"
    game = SimpleNamespace(serial=serial, version="01.10")
    sony_0110 = SimpleNamespace(serial=serial, version="01.10", size_bytes=25530528)
    harness = _run_updates_found(game, [sony_0110])

    assert harness.lookup_state[serial] == "ok"
    assert harness.engine.updates[serial] == [], (
        "Sony still publishes 01.10, but the installed 01.10 must not be offered or downloaded again"
    )


def test_updates_found_keeps_only_newer_packages_and_preserves_unknown_version_behavior(tmp_path):
    serial = "BLUS30089"
    updates = [
        SimpleNamespace(serial=serial, version="01.02", size_bytes=10),
        SimpleNamespace(serial=serial, version="01.05", size_bytes=20),
        SimpleNamespace(serial=serial, version="01.10", size_bytes=30),
    ]
    installed_0105 = SimpleNamespace(serial=serial, version="01.05")
    harness = _run_updates_found(installed_0105, updates)
    assert [u.version for u in harness.engine.updates[serial]] == ["01.10"]

    unknown_installed = SimpleNamespace(serial=serial, version=None)
    harness = _run_updates_found(unknown_installed, updates)
    assert [u.version for u in harness.engine.updates[serial]] == ["01.02", "01.05", "01.10"], (
        "an unknown installed version must not hide packages the user can still request"
    )


def test_download_folder_uses_sony_package_name_not_tmdb_display_name(tmp_path, monkeypatch):
    serial = "BLUS30089"
    sony_name = "Assassins Creed 110"
    tmdb_name = "Assassins Creed"
    pkg = {
        "version": "01.10",
        "size": 25530528,
        "sha1": "19c814554365e86417bdb325bbfa603e454702d8",
        "url": "http://b0.ww.np.dl.playstation.net/tppkg/np/BLUS30089/BLUS30089_T4/be16719a2ae20da7/UP0001-BLUS30089_00-ASSASSINPATCH001-PE.pkg",
        "drm_free": False,
    }
    engine = engine_module.UpdateEngine.__new__(engine_module.UpdateEngine)
    engine._lock = threading.Lock()
    engine.library = [GameInfo(serial=serial, title="Assassin's Creed 1.10")]
    engine.updates = {}
    engine.names = {}
    engine.package_names = {serial: tmdb_name}
    engine.art = {}
    engine.rpcs3_dir = "I:/RPCS3"
    engine.downloads_dir = str(tmp_path)
    engine._pkgs = {}
    engine._pending_pkgs = {}
    engine.metadata_warnings = {}
    engine._stop_events = {}
    engine._emit = lambda kind, **data: None
    engine._attach_art = lambda *_args, **_kwargs: None

    monkeypatch.setattr(
        engine_module,
        "lookup_with_meta",
        lambda _serial, timeout, rpcs3_dir: (sony_name, [pkg], tmdb_name, b""),
    )
    engine_module.UpdateEngine._lookup_one_worker(engine, serial)
    assert engine.names[serial] == tmdb_name, "the card should keep the TMDB display name"

    class ImmediateThread:
        def __init__(self, target, daemon=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(engine_module.threading, "Thread", ImmediateThread)
    planned = []

    def capture_download(items, progress_cb=None, stop_event=None):
        planned.extend(items)
        return []

    monkeypatch.setattr(engine_module, "download_batch", capture_download)
    engine.start_download(serial)

    assert len(planned) == 1
    destination = planned[0][1]
    assert destination.parent.name == "[BLUS30089] Assassins Creed 110", (
        "the TMDB display name must not create a second download folder and bypass PKG reuse"
    )
    assert destination.name == "UP0001-BLUS30089_00-ASSASSINPATCH001-PE.pkg"
    assert engine.package_names[serial] == sony_name


def test_updates_found_refreshes_header_count_from_filtered_updates(tmp_path):
    serial = "BLUS30089"
    installed = GameInfo(serial=serial, title="Assassin's Creed 1.10", version="01.10")
    other = GameInfo(serial="BCUS98148", title="LittleBigPlanet", version="01.00")
    harness = UpdatesFoundHarness(installed, [UpdateInfo(serial=serial, version="01.10")])
    harness.engine.library.append(other)
    harness.engine.updates[other.serial] = [UpdateInfo(serial=other.serial, version="01.18")]

    count_label = CountLabel()
    harness.count_label = count_label
    gui_app.PS3RPCS3GameUpdaterApp._on_updates_found(harness, {"serial": serial})

    assert harness.engine.updates[serial] == []
    assert count_label.text == "2 games · 1 need updates", (
        "the header must use the same already-installed filtering as the footer and tiles"
    )


def test_classify_pkgs_drops_equal_installed_version_when_identity_matches():
    serial = "BLUS30089"
    game = GameInfo(serial=serial, title="Assassin's Creed 1.10", version="01.10")
    pkg = {
        "version": "01.10",
        "size": 25530528,
        "sha1": "19c814554365e86417bdb325bbfa603e454702d8",
        "url": "http://b0.ww.np.dl.playstation.net/tppkg/np/BLUS30089/BLUS30089_T4/be16719a2ae20da7/UP0001-BLUS30089_00-ASSASSINPATCH001-PE.pkg",
        "drm_free": False,
    }
    updates, pkgs, warning = engine_module._classify_pkgs(
        serial, game, [pkg], "Assassins Creed 110", "Assassins Creed"
    )
    assert updates == []
    assert pkgs == []
    assert warning == "", "matching identity + installed 01.10 must not warn"


def test_classify_pkgs_keeps_newer_and_drops_equal_and_older():
    serial = "BLUS30089"
    game = GameInfo(serial=serial, title="Assassin's Creed 1.10", version="01.10")

    def make_pkg(version):
        return {
            "version": version, "size": 1, "sha1": "",
            "url": "http://x/" + version + ".pkg", "drm_free": False,
        }

    incoming = [make_pkg(v) for v in ("01.02", "01.05", "01.10", "01.11")]
    updates, pkgs, warning = engine_module._classify_pkgs(
        serial, game, incoming, "Assassins Creed 110", "Assassins Creed"
    )
    assert [u.version for u in updates] == ["01.11"]
    assert [p["version"] for p in pkgs] == ["01.11"]
    assert warning == ""


def test_same_game_identity_strips_sony_version_suffix():
    # BCUS98174: installed 01.11 is already in place, but Sony's package
    # name appends the version ("The Last of Us 111"), so a plain
    # equality check against the installed title ("The Last of Us")
    # must not reject it as a different game.
    assert engine_module._same_game_identity(
        "The Last of Us", "The Last of Us 111", "The Last of Us"
    ), "Sony version suffix must not break identity"
    assert engine_module._same_game_identity(
        "The Last of Us 1.11", "The Last of Us 111", "The Last of Us"
    ), "SFO title with a version suffix must also match"
    assert engine_module._same_game_identity(
        "Assassin's Creed 1.10", "Assassins Creed 110", "Assassins Creed"
    ), "the Assassin's Creed suffix case must still match"
    assert not engine_module._same_game_identity(
        "DARK SOULS", "Dead Space 2", "Dead Space 2"
    ), "a genuinely different SFO title must still conflict"


def test_same_game_identity_strips_only_matching_version_suffix():
    # The trailing number is a version tag only when it decodes to
    # major * 100 + minor (111 = 01.11, 110 = 01.10, 102 = 01.02).
    assert engine_module._version_code("01.11") == 111
    assert engine_module._version_code("01.10") == 110
    assert engine_module._version_code("01.02") == 102
    assert engine_module._strip_version_suffix("thelastofus111", 111) == "thelastofus"
    assert engine_module._strip_version_suffix("deadspace2", 102) == "deadspace2"
    assert engine_module._strip_version_suffix("deadspace3", 102) == "deadspace3"
    assert engine_module._strip_version_suffix("assassinscreed110", 110) == "assassinscreed"
    # Dead Space 2 and Dead Space 3 must stay different games.
    assert engine_module._same_game_identity(
        "Dead Space 2", "Dead Space 2", "Dead Space 2", version="01.02"
    ), "Dead Space 2 must match its own Sony name"
    assert engine_module._same_game_identity(
        "Dead Space 3", "Dead Space 3", "Dead Space 3", version="01.02"
    ), "Dead Space 3 must match its own Sony name"
    assert not engine_module._same_game_identity(
        "Dead Space 2", "Dead Space 3", "Dead Space 3", version="01.02"
    ), "Dead Space 2 must not match Dead Space 3's Sony name"


def test_classify_pkgs_drops_equal_dead_space_2_version_when_identity_matches():
    serial = "BLUS30624"
    # Installed 01.02 is already in place; Sony still publishes 01.02.
    game = GameInfo(serial=serial, title="Dead Space 2", version="01.02")
    pkg = {
        "version": "01.02", "size": 27265056,
        "sha1": "d12e5f22b0a0209865878c9ab51129bedf5be795",
        "url": "http://b0.ww.np.dl.playstation.net/tppkg/np/BLUS30624/BLUS30624_T2/afe282ff58a59546/UP0006-BLUS30624_00-DEDSPC2PATCH0001-A0102-V0100-PE.pkg",
        "drm_free": False,
    }
    updates, pkgs, warning = engine_module._classify_pkgs(
        serial, game, [pkg], "Dead Space 2", "Dead Space 2"
    )
    assert updates == [], "installed 01.02 must drop Sony's 01.02"
    assert pkgs == []
    assert warning == "", "matching identity + installed 01.02 must not warn"


def test_classify_pkgs_drops_equal_last_of_us_version_when_identity_matches():
    serial = "BCUS98174"
    # Installed APP_VER is 01.11; Sony still publishes 01.11.
    game = GameInfo(serial=serial, title="The Last of Us", version="01.11")
    pkg = {
        "version": "01.11", "size": 284414928,
        "sha1": "5f978c88721962b54f5b12053ee06f896ef3b4a1",
        "url": "http://b0.ww.np.dl.playstation.net/tppkg/np/BCUS98174/BCUS98174_T11/e5171f7aa057da9a/UP9000-BCUS98174_00-LASTOFUSPATCH111-A0111-V0100-PE.pkg",
        "drm_free": False,
    }
    updates, pkgs, warning = engine_module._classify_pkgs(
        serial, game, [pkg], "The Last of Us 111", "The Last of Us"
    )
    assert updates == [], "installed 01.11 must drop Sony's 01.11"
    assert pkgs == []
    assert warning == "", "matching identity + installed 01.11 must not warn"


def test_classify_pkgs_keeps_all_on_identity_conflict():
    serial = "BLUS30782"
    # The installed folder's SFO says DARK SOULS while PSN/TMDB say Dead Space 2,
    # so APP_VER is not a safe signal and every published package stays.
    game = GameInfo(serial=serial, title="DARK SOULS", version="01.09")
    incoming = [
        {"version": "01.06", "size": 1, "sha1": "", "url": "http://x/a.pkg", "drm_free": False},
        {"version": "01.09", "size": 1, "sha1": "", "url": "http://x/b.pkg", "drm_free": False},
    ]
    updates, pkgs, warning = engine_module._classify_pkgs(
        serial, game, incoming, "Dead Space 2", "Dead Space 2"
    )
    assert [p["version"] for p in pkgs] == ["01.06", "01.09"]
    assert [u.version for u in updates] == ["01.06", "01.09"]
    assert warning


def test_start_download_uses_pending_pkgs_not_raw_pkgs(tmp_path, monkeypatch):
    serial = "BLUS30089"
    raw = [
        {"version": "01.10", "size": 10, "sha1": "", "url": "http://x/0110.pkg", "drm_free": False},
        {"version": "01.11", "size": 20, "sha1": "", "url": "http://x/0111.pkg", "drm_free": False},
    ]
    engine = engine_module.UpdateEngine.__new__(engine_module.UpdateEngine)
    engine._lock = threading.Lock()
    engine.library = [GameInfo(serial=serial, title="Assassin's Creed 1.10", version="01.10")]
    engine.updates = {}
    engine._pending_pkgs = {serial: [raw[1]]}   # only 01.11 is pending
    engine._pkgs = {serial: raw}                 # raw still holds both (audit only)
    engine.names = {}
    engine.package_names = {serial: "Assassins Creed 110"}
    engine.art = {}
    engine.rpcs3_dir = "I:/RPCS3"
    engine.downloads_dir = str(tmp_path)
    engine.metadata_warnings = {}
    engine._stop_events = {}
    engine._emit = lambda kind, **data: None

    class ImmediateThread:
        def __init__(self, target, daemon=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(engine_module.threading, "Thread", ImmediateThread)
    planned = []

    def capture_download(items, progress_cb=None, stop_event=None):
        planned.extend(items)
        return []

    monkeypatch.setattr(engine_module, "download_batch", capture_download)
    engine.start_download(serial)

    assert [p["version"] for p, _ in planned] == ["01.11"], (
        "start_download must queue the pending list, not the raw Sony audit list"
    )


# --- v2.0.5: SHA-1 is the body hash (last 32 bytes are the trailer) ---

def test_sha1_of_pkg_body_ignores_last_32_bytes(tmp_path):
    content = b"package body bytes"
    good = tmp_path / "good.pkg"
    good.write_bytes(pkg_bytes(content))
    assert core.sha1_of_pkg_body(good) == hashlib.sha1(content).hexdigest()
    assert downloader.sha1_of_pkg_body(good) == hashlib.sha1(content).hexdigest()
    # Files of 32 bytes or less hash as the empty body, without crashing.
    for size in (0, 10, 32):
        tiny = tmp_path / f"tiny-{size}.pkg"
        tiny.write_bytes(b"x" * size)
        assert core.sha1_of_pkg_body(tiny) == hashlib.sha1(b"").hexdigest()


def test_good_fresh_download_is_verified_without_warning(tmp_path, monkeypatch):
    content = b"good fresh package body"
    body = pkg_bytes(content)
    pkg = package("https://cdn.example/update.pkg", body,
                  sha1=hashlib.sha1(content).hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: FakeResponse(body, declared_size=len(body)))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert "WARNING:" not in message
    assert message == "ok — size and SHA-1 verified"
    assert Path(path).read_bytes() == body


def test_good_existing_file_is_verified_without_warning(tmp_path, monkeypatch):
    content = b"good existing package body"
    body = pkg_bytes(content)
    final = tmp_path / "update.pkg"
    final.write_bytes(body)
    pkg = package("https://cdn.example/update.pkg", body,
                  sha1=hashlib.sha1(content).hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: pytest.fail("a valid existing file should be reused"))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert "WARNING:" not in message
    assert message == "already present — size and SHA-1 verified"
    assert path == str(final)


def test_one_changed_byte_same_size_warns_fresh(tmp_path, monkeypatch):
    content = b"one byte changed package body"
    body = pkg_bytes(content)
    changed = bytes([body[0] ^ 0xFF]) + body[1:]
    assert len(changed) == len(body)
    pkg = package("https://cdn.example/update.pkg", changed,
                  sha1=hashlib.sha1(content).hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: FakeResponse(changed, declared_size=len(changed)))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert "WARNING:" in message
    assert "checksum does not match" in message
    assert Path(path).read_bytes() == changed


def test_one_changed_byte_same_size_warns_existing(tmp_path, monkeypatch):
    content = b"one byte changed existing body"
    body = pkg_bytes(content)
    changed = bytes([body[0] ^ 0xFF]) + body[1:]
    final = tmp_path / "update.pkg"
    final.write_bytes(changed)
    pkg = package("https://cdn.example/update.pkg", changed,
                  sha1=hashlib.sha1(content).hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: pytest.fail("an existing file should be reused"))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert "WARNING:" in message
    assert "checksum does not match" in message
    assert path == str(final)


def test_whole_file_hash_is_not_accepted_as_match(tmp_path, monkeypatch):
    body = b"whole file hash test body, long enough to matter"
    assert len(body) > 32
    pkg = package("https://cdn.example/update.pkg", body,
                  sha1=hashlib.sha1(body).hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: FakeResponse(body, declared_size=len(body)))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert "WARNING:" in message, "hashing the whole file must not match Sony"
    assert Path(path).read_bytes() == body


def test_ten_byte_file_does_not_crash(tmp_path, monkeypatch):
    body = b"0123456789"
    assert len(body) == 10
    pkg = package("https://cdn.example/update.pkg", body,
                  sha1=hashlib.sha1(b"").hexdigest())
    monkeypatch.setattr(core.requests, "get",
                        lambda *a, **k: FakeResponse(body, declared_size=len(body)))
    path, ok, message = core.download_pkg(pkg, tmp_path)
    assert ok, message
    assert Path(path).read_bytes() == body
    tiny = tmp_path / "tiny.pkg"
    tiny.write_bytes(body)
    assert core.sha1_of_pkg_body(tiny) == hashlib.sha1(b"").hexdigest()
