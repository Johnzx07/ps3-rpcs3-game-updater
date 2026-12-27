v2.0.5 - the warning that cried "damaged" on every perfect file

One bug this time. Same hunting as v2.0.2, v2.0.3 and v2.0.4, just one, and it was in the one place you trust most: the check that says a download is good. Here it is in plain words, with an honest grade for how bad it actually was.

## What changed since v2.0.4

Nothing to look at. The library view is the same as v2.0.4 - compact cards, details sidebar on the right, YouTube and Ko-fi buttons in the header. The fix is in the code, not the picture. Click any card (or its Details button) for the side panel: title, serial, installed version, latest patch found on Sony's servers, size, source folder, and the update list with Download / install-in-RPCS3 buttons right below.

## How bad was this bug?

The same scale as v2.0.2, v2.0.3 and v2.0.4, so the grades mean the same thing:

- **A** - your-weekend-killer: crashes on open, wrong files installed, data at risk.
- **B** - feature-lie: something you use quietly stopped working or shows the wrong thing. Workaround exists, but you had to know.
- **C** - landmine: hadn't gone off yet, probably never would have, but it sat on a path I trust.

| # | Bug | Grade | How bad |
|---|-----|-------|---------|
| 1 | Every update warned, even perfect ones | **B** | 6/10 |

## Bug 1 - every update warned, even perfect ones (B)

**What you saw:** every update said `WARNING: SHA-1 differs from Sony's listing`. Even the good ones. A file that was perfect got the same warning as a file that was damaged, so the warning meant nothing. You could not tell which one you had.

**What was actually going on:** Sony's `sha1sum` is not the SHA-1 of the whole file. It is the SHA-1 of the package without its last 32 bytes. Those last 32 bytes hold that same SHA-1 (20 bytes) and 12 zero bytes. The app hashed the whole file, so it never matched Sony's listing - every time, on every package. The old explanation in the code and the docs, "Sony sometimes lists a stale hash", was wrong. I checked three real packages: whole file, 0 of 3 matched Sony; without the last 32 bytes, 3 of 3 matched. That is what was going on. The install itself always worked - RPCS3 checks the signature itself. Only the warning lied.

**Fix:** the app now hashes the package body only, without its last 32 bytes. A match is verified with no warning. A mismatch still keeps the file, still says `WARNING:`, but now says what it means: checksum does not match Sony's listing, the file may be damaged, delete it and download again. The files people already downloaded are most likely fine - they installed, and the install was never the problem.

## Numbers

- Test suite: 37 checks, all green on the machine that ships this build. The new checks are offline - package-like bytes, one changed byte, a 10-byte file - so they pass on any PC without internet, and they fail loudly if the old whole-file hash ever comes back.
- Real packages checked against Sony's list: 3 of 3 verified (BLUS30118, BLUS30377, BLUS31206).
## Small print

| | |
|---|---|
| App version everywhere | 2.0.5 (header, app data, exe properties tab) |
| App icon | unchanged - the PS3 tower lives |
| Update | just run the new exe over the old one; settings, art cache and download folders stay put |
| Your downloaded .pkg files | untouched and still valid - the warning never rewrites a complete file |
| Requirements | Windows x64, nothing else. The YouTube and Ko-fi buttons from v2.0.3 open in your normal browser; the app itself still only talks to Sony's update servers |
| File integrity | v2.0.5 exe SHA-256 `c085b00e7248be61148edb1583206833649e8a365efe57dc87b3ab744c8cd1eb` (also in `SHA256SUMS.txt` in this repo). Unsigned community build - if Windows SmartScreen warns, that's expected; verify the checksum and run it |

## Found something weird?

Reply on this release or open an issue - I read all of it, and small tools like this get fixed faster than big ones.

New PS3 deep-dives and gaming clips drop on [youtube.com/@TheNewGamePluss](https://www.youtube.com/@TheNewGamePluss). And if this app saved you an afternoon: [ko-fi.com/thenewgameplus](https://ko-fi.com/thenewgameplus) - every coffee funds the next bug hunt. - John
