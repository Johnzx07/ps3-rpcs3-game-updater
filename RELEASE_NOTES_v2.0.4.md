v2.0.4 — three bugs fixed, and the numbers finally agree

This one came out of sitting down with my own code and hunting, same as v2.0.2 and v2.0.3. Three bugs. None of them could brick anything, but two of them made the app show the wrong thing at exactly the moments you rely on, and one made it hand RPCS3 a file that was not ready yet. Here is everything, in plain words, with honest grades for how bad each bug actually was.

## See it running

![The library view with the new YouTube and Ko-fi buttons in the header](https://github.com/Johnzx07/ps3-rpcs3-game-updater/releases/download/v2.0.3/screenshot-main.png)

*Real library, real updates found: MAG waiting on 02.12, Resistance 3 on 01.20 (+3 earlier). Top-right, left of Settings, the two new buttons — red play badge and Ko-fi cup, both hand-drawn as SVG masters (in `assets/svg/`), rasterized to app-sized PNGs. If a machine can't load the images, the buttons fall back to plain text labels: the links physically cannot disappear.*

![A game card clicked open — details sidebar on the right](https://github.com/Johnzx07/ps3-rpcs3-game-updater/releases/download/v2.0.3/screenshot-details.png)

*Click any card (or its Details button) for the side panel: title, serial, installed version, latest patch found on Sony's servers, size, source folder, and the update list with Download / install-in-RPCS3 buttons right below.*

## How bad were these bugs?

The same scale as v2.0.2 and v2.0.3, so the grades mean the same thing:

- **A** — your-weekend-killer: crashes on open, wrong files installed, data at risk.
- **B** — feature-lie: something you use quietly stopped working or shows the wrong thing. Workaround exists, but you had to know.
- **C** — landmine: hadn't gone off yet, probably never would have, but it sat on a path I trust.

| # | Bug | Grade | How bad |
|---|-----|-------|---------|
| 1 | The version check stripped every trailing number | **B** | 7/10 |
| 2 | The header counted updates the tiles had already dropped | **C+** | 4/10 |
| 3 | The install offer fired before the batch was really done | **B−** | 5.5/10 |

Nothing scored an A this round. The only A this app has ever earned was the v2.0.2 game-ID parser. These three are its smaller cousins.

## Bug 1 — the version check stripped every trailing number (B)

**What you saw:** a game you had already updated still showed an update waiting. The Last of Us was on 01.11 and still offered 01.11, and Assassin's Creed did the same on 01.10. You would download the same patch twice and wonder why.

**What was actually going on:** the check compared the installed title with Sony's package name as plain text. Sony appends the version code to the package name — "The Last of Us 111" for 01.11, "Assassins Creed 110" for 01.10. The old code stripped every trailing digit, which was right for those two, but it would have stripped the 2 in "Dead Space 2" and the 3 in "Dead Space 3" too, so those two games would look like the same game. The 2 and 3 are part of the title, not the version.

**Fix:** now it strips the trailing number only when that number matches the package version. 111 matches 01.11, 110 matches 01.10, 102 matches 01.02. Dead Space 2 and Dead Space 3 stay different games. Two tests cover this, and both fail on the old code.

## Bug 2 — the header counted updates the tiles had already dropped (C+)

**What you saw:** the top line said "47 games • 28 need updates" while the tiles only showed 8 of them. The footer was right, the header was wrong, and I kept wondering which one to trust.

**What was actually going on:** the header counted the raw Sony list — every published package. The tiles had already filtered out the ones you had installed. Two lists, same screen, different answers.

**Fix:** the header now counts the same filtered list as the footer. One list, one answer. The library came out at 8 of 47 need updates, and that is what both lines say now.

## Bug 3 — the install offer fired before the batch was really done (B−)

**What you saw:** you downloaded an update, the bar finished, and the "install in RPCS3 now?" prompt came up — but one file in the batch was missing, so RPCS3 got a folder with a hole in it. You had to drag the .pkg in yourself like in 2019 and never knew the feature existed for you.

**What was actually going on:** pure paperwork. The batch planned a file name, the downloader saved under the URL's own name, and the check before the offer looked for the planned name. For DRM-free updates the planned name never existed, so the check filtered everything out and the prompt quietly never fired.

**Fix:** the batch now reports the path actually written, so the check passes and the prompt returns. Your download was always byte-for-byte correct — only the helpful ending was missing. But this feature exists precisely for the one-tap crowd, and DRM-free updates are what people go out of their way to grab.

## Numbers

- 14 files changed, +1505 / −134. Every fix smaller than the paragraph explaining it.
- Test suite: 30 checks, all green on the machine that ships this build. The 2 new checks are offline (synthetic PARAM.SFO files, forced version-suffix cases) so they pass on any PC without internet — and they fail loudly if these bugs ever come back.
- The updater went 246 → 463 downloads between Nov 2 and Nov 17. When I said "nobody uses these little tools", the numbers said otherwise. This update is partly your fault.

## Small print

| | |
|---|---|
| App version everywhere | 2.0.4 (header, app data, exe properties tab) |
| App icon | unchanged — the PS3 tower lives |
| Update | just run the new exe over the old one; settings, art cache and download folders stay put |
| Your downloaded .pkg files | untouched and still valid — Bug 3 was reporting, never files |
| Requirements | Windows x64, nothing else. The new buttons open in your normal browser; the app itself still only talks to Sony's update servers |
| File integrity | v2.0.4 exe SHA-256 `e535860779750e674bfadf983a218ed8f97c4c5f4871ef3314c7052f9c126951` (also in `SHA256SUMS.txt` in this repo). Unsigned community build — if Windows SmartScreen warns, that's expected; verify the checksum and run it |

## Found something weird?

Reply on this release or open an issue — I read all of it, and small tools like this get fixed faster than big ones.

New PS3 deep-dives and gaming clips drop on [youtube.com/@TheNewGamePluss](https://www.youtube.com/@TheNewGamePluss). And if this app saved you an afternoon: [ko-fi.com/thenewgameplus](https://ko-fi.com/thenewgameplus) — every coffee funds the next bug hunt. — John
