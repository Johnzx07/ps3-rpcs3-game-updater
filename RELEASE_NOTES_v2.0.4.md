v2.0.4 - already-installed games finally say so, and cut-off downloads stop

This one came out of sitting down with my own code and hunting, same as v2.0.2 and v2.0.3. Seven bugs. None of them could brick anything, but one made the app hand RPCS3 a file that was not ready yet, two made it show the wrong thing at exactly the moments you rely on, and one made it offer you a patch you had already installed. Here is everything, in plain words, with honest grades for how bad each bug actually was.

## What changed since v2.0.3

The library view is the same as v2.0.3 - compact cards, details sidebar on the right, YouTube and Ko-fi buttons in the header. Nothing new to look at this round; the fixes are in the code, not the picture. Click any card (or its Details button) for the side panel: title, serial, installed version, latest patch found on Sony's servers, size, source folder, and the update list with Download / install-in-RPCS3 buttons right below.

## How bad were these bugs?

The same scale as v2.0.2 and v2.0.3, so the grades mean the same thing:

- **A** - your-weekend-killer: crashes on open, wrong files installed, data at risk.
- **B** - feature-lie: something you use quietly stopped working or shows the wrong thing. Workaround exists, but you had to know.
- **C** - landmine: hadn't gone off yet, probably never would have, but it sat on a path I trust.

| # | Bug | Grade | How bad |
|---|-----|-------|---------|
| 1 | Already-installed packages offered again | **B** | 7/10 |
| 2 | Cut-off download kept when Sony listed a SHA-1 | **A** | 8/10 |
| 3 | Install offer fired before the batch was really done | **B-** | 5.5/10 |
| 4 | Distinct packages dropped by the version + hash dedupe | **C+** | 4/10 |
| 5 | RPCS3's own SFO files unread | **B** | 6.5/10 |
| 6 | Header counted a filtered view and lagged the footer | **C** | 3/10 |
| 7 | DRM-free files saved without the planned name | **C** | 2/10 |

Nothing scored an A until Bug 2. The only A this app had before was the v2.0.2 game-ID parser. These are its smaller cousins, except Bug 2.
## Bug 1 - already-installed packages offered again (B)

**What you saw:** a game you had already updated still showed an update waiting. The Last of Us was on 01.11 and still offered 01.11, and Assassin's Creed did the same on 01.10. You would download the same patch twice and wonder why.

**What was actually going on:** v2.0.3 never compared Sony's packages with the installed version. There was no `_same_game_identity` and no installed-version filter at all. The engine stored every published package as an update, and the tiles showed all of them. The root SFO's `APP_VER` was not read, so the app had nothing to compare against.

**Fix:** `_classify_pkgs` now filters out packages at or below the installed `APP_VER`, and `_pending_pkgs` is the only list the download uses. `_same_game_identity` checks that the SFO title, Sony's package name, and the display name all name the same game before it suppresses a package, and it strips a trailing number only when that number matches the package version. 111 matches 01.11, 110 matches 01.10, 102 matches 01.02. Dead Space 2 and Dead Space 3 stay different games. If the identity does not match, all published packages stay instead of hiding a possibly needed update.

## Bug 2 - the cut-off download kept when Sony listed a SHA-1 (A)

**What you saw:** you downloaded an update, the app said ok, and the file was short. Cut off. You installed a broken package and never knew.

**What was actually going on:** `download_pkg` only checked the byte count when Sony listed no SHA-1. With a SHA-1 on record, a short response fell through to the hash check and returned ok with a warning, renamed to the final name. A complete file with a stale Sony hash is fine - that is the warning case. A short file is not fine, but the code treated both the same.

**Fix:** the byte count is checked first, for every download. A short response is deleted and fails the batch, never renamed. A complete file with a different hash is kept with a warning and handed off, because RPCS3 validates the signature itself. This is the most serious bug in this release.
## Bug 3 - the install offer fired before the batch was really done (B-)

**What you saw:** you downloaded an update, the bar finished, and the "install in RPCS3 now?" prompt came up - but one file in the batch was missing, so RPCS3 got a folder with a hole in it. Or RPCS3 got the whole download folder, with old packages from earlier downloads in it, and installed those again.

**What was actually going on:** the offer fired if any package completed, even if others failed. And the installer was handed the raw download folder, which RPCS3 expands recursively - every PKG in there, not just this batch. The DRM-free prompt problem was already fixed in v2.0.3, when `download_batch` started reporting the path actually written. This was a different hole: a partial batch, and a folder with too many files in it.

**Fix:** the offer only fires when every package is complete, and it warns on missing files. `_prepare_rpcs3_handoff` builds a separate queue folder containing only this batch, numbered `0001_`, `0002_`, in download order. RPCS3 gets exactly those, nothing old.

## Bug 4 - distinct packages dropped by the version + hash dedupe (C+)

**What you saw:** a package missing from the list, even though Sony published it.

**What was actually going on:** `fetch_updates` deduped by version + SHA-1. Two distinct packages with the same version and the same hash - Sony omits hashes for some packages - collapsed into one. The SHA-1 was read only from `<package>`, not from `<tag>` for DRM-free entries. And any non-200 answer was treated as "no updates", including server errors.

**Fix:** dedupe by URL, so the same package listed twice is still one package, but two different URLs stay two. The SHA-1 is read from `<package>` or `<url>`. 404 means no updates; other HTTP errors raise instead of pretending the game is up to date.

## Bug 5 - RPCS3's own SFO files unread (B)

**What you saw:** the cards were not blank. They showed the title from `games.yml` - the folder's path name - and the version from the version-named subfolder, `01.11` or `01.10`. The SFO in the folder was ignored, so the card showed the folder's name, not the game's `TITLE`, and the version came from the folder name, not `APP_VER`.

**What was actually going on:** `read_sfo_strings` only understood classic `SFB` files, with the entry table at offset 32. RPCS3's `dev_hdd0` files use the `\0PSF` header/index layout, so they returned `{}`. The serial was taken from `SERIAL` instead of `TITLE_ID`. `build_library` only filled the title from the SFO when `games.yml` had none, and `_installed_version_from_folder` returned the version-named subfolder, not `APP_VER`.

**Fix:** `_read_psf_strings` handles the `\0PSF` layout, `TITLE_ID` has priority, the SFO title takes precedence over the path-derived `games.yml` name, and the version falls back to `APP_VER` when there is no version-named subfolder. That is what lets Bug 1 compare against the installed version at all.
## Bug 6 - the header counted a filtered view and lagged the footer (C)

**What you saw:** the top line said one number, the footer said another - or the top line stayed stale while the footer moved.

**What was actually going on:** the header counted games in the current filtered view, the footer counted all serials in the update store, and the header was not refreshed after each lookup in v2.0.3. With no filter they agreed; with a filter or during a scan they did not.

**Fix:** `_update_count_label` refreshes the header from the same filtered pending list as the footer, after every lookup, error, and scan finish. One list, one answer. The library came out at 8 of 47 need updates, and that is what both lines say now.

## Bug 7 - DRM-free files saved without the planned name (C)

**What you saw:** a DRM-free file saved under the URL's own name, not the "DRM-Free <file>" name the plan promised.

**What was actually going on:** `plan_downloads` planned the DRM-free prefix, but `download_pkg` used the URL basename and ignored `dest_name`. The v2.0.3 fix made `download_batch` report the actual path, so the install prompt fired. The filename itself was still not the planned one.

**Fix:** `download_pkg` now honors `dest_name`, so the file lands under the planned name, and the batch reports the path actually written.

## Numbers

- Test suite: 30 checks, all green on the machine that ships this build. The new checks are offline - version-suffix cases, truncated downloads, and the handoff queue - so they pass on any PC without internet, and they fail loudly if these bugs ever come back.
## Small print

| | |
|---|---|
| App version everywhere | 2.0.4 (header, app data, exe properties tab) |
| App icon | unchanged - the PS3 tower lives |
| Update | just run the new exe over the old one; settings, art cache and download folders stay put |
| Your downloaded .pkg files | untouched and still valid - Bug 2 only stops short downloads, it never rewrites a complete file |
| Requirements | Windows x64, nothing else. The YouTube and Ko-fi buttons from v2.0.3 open in your normal browser; the app itself still only talks to Sony's update servers |
| File integrity | v2.0.4 exe SHA-256 `079bab5f451f424282eda52b8850c84ef774faa223a912dbc8caa7b638d9346c` (also in `SHA256SUMS.txt` in this repo). Unsigned community build - if Windows SmartScreen warns, that's expected; verify the checksum and run it |

## Found something weird?

Reply on this release or open an issue - I read all of it, and small tools like this get fixed faster than big ones.

New PS3 deep-dives and gaming clips drop on [youtube.com/@TheNewGamePluss](https://www.youtube.com/@TheNewGamePluss). And if this app saved you an afternoon: [ko-fi.com/thenewgameplus](https://ko-fi.com/thenewgameplus) - every coffee funds the next bug hunt. - John
