# Wolfenstein 3D Map Viewer

A single-page map viewer for all 60 levels of Wolfenstein 3D, with level info, speedrun records, hints for the awkward secret walls, and an optional live tracker that shows where you are in the game.

**Live site:** https://wolf3d-map.vercel.app/

There is nothing to install and nothing to build. It is one HTML file (`index.html`). Open it in a browser, or host it anywhere that serves static files.

## What it does

- **Maps for every level:** 6 episodes of 10 floors, including each episode's Boss (Floor 9) and Secret (Floor 10) levels. Move between levels with the Back and Forward buttons, the dropdown, or the table of quick links at the bottom of the page. Click or tap the map to open it large. Scroll or pinch to zoom, drag to move. Left and right arrows (or the Back and Forward buttons) change level.
- **More than one map per level.** Where there are extra maps (route maps, guide maps, wiki maps) arrows appear beside the map to switch between them, on the page and in the zoomed view.
- **Level info from the Wolfenstein Wiki.** Stats, layout, strategy, secrets, walkthrough video and so on, in collapsible sections with a contents box. Each level's info is fetched once per visit and remembered, and the next and previous maps are loaded quietly in the background so switching is quick. One switch keeps every section open or closed, and remembers your choice.
- **Links to the level's wiki article and to the Steam guide**, which opens at the section for the current level.
- **Speedrun records** from speedrun.com, plus whatever the wiki says about speedrunning for that level. Where the fastest "100%" run has only a few secrets, the nearest run with (nearly) all of them is listed too.
- **Download maps.** The **Download maps** box under the map saves the map on screen as a picture, or zips up all of a level's maps, a whole episode, all 60 standard maps, the Steam guide maps, or everything. Each zip has a short `Credits.txt` inside. The zip is made in your browser, nothing is uploaded.
- **Warnings and hints.** Levels with a wall that can block other secrets (Episode 2 Floor 8, the Aardwolf maze, and Episode 4 Floor 2) have a warning box. In the zoomed map a "Warning & solution" button opens the same text beside the map.
- **Score estimates** for each level, including the end-of-level bonuses and par time, with an allowance for floors that can't reach 100%.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `←` / `→` | Previous / next level |
| `Space` or `Enter` | Open the large map |
| `Space`, `Enter` or `Esc` | Close the large map |
| `+` / `-` | Zoom in / out (large map) |
| `0` | Fit the map to the screen (large map) |
| `←` / `→` | Switch between a level's maps when the large map fits the screen; move the map when zoomed in |
| `↑` / `↓` | Move the map when zoomed in |

## Running and hosting it

Open `index.html` in a browser. It needs an internet connection, because the maps and level info are loaded from the wiki and other sites.

To host it, put it anywhere that serves static files. On GitHub Pages: **Settings → Pages**, choose the `main` branch and save. The live site above is hosted on Vercel.

## How it works

- **Maps:** the images are loaded directly from the wiki's image server. Each file's folder is the first character, then the first two characters, of the MD5 hash of its file name (for example `WOLF3D_E2M01.PNG` is in `a/ad/`). These folders are in the `mapPaths` list at the top of the script. Extra maps come from `extraMaps` (a few hand-picked ones), from the Steam guide (`steamGuideMaps`), and from the Map section of each level's wiki page.
- **Level info:** when the level changes, the page asks the wiki's MediaWiki API for that level's page and picks out the intro, the stats table and every section except the map and a few others. If the normal request is blocked by the browser, it falls back to a script-tag request.
- **Records:** the page asks the speedrun.com API for each level's records, the first time you look at that level in a visit.
- **Downloads:** the page fetches each picture itself and builds the zip in your browser. That only works for pictures whose server allows the page to copy them. Any that it can't copy are left out and listed in the box, and a single map that can't be copied is opened in a new tab instead.
- **Safety:** wiki content is cleaned before it is shown. Scripts, styles and frames are removed, and so are all attributes except the addresses of links and pictures. Only links to other wiki pages are kept, and pictures are kept only if they come from the wiki's own image servers.

## Configuration

All settings are at the top of the `<script>` block.

| Setting | What it does |
| --- | --- |
| `mapPaths` | Image folder for each level |
| `steamSectionIds` | Steam guide section ID for each level |
| `STEAM_HASH_PREFIX` | What goes between the guide address and the section ID (currently `#`) |
| `steamGuideMaps` | The Steam guide's map picture for each level |
| `extraMaps` | Extra maps for a level, shown after the standard map |
| `levelWarnings` | Hand-written warning and solution boxes for levels |
| `secretsOverrides` | Levels where the fastest "100%" run found only a few secrets, and the nearest run that found (nearly) all of them |
| `scoreAdjustments` | Floors that can't reach 100% of everything, so the score sums use the real bonus and points |
| `youtubeIds` | YouTube ids for the wiki's walkthrough videos, if a thumbnail doesn't go straight to YouTube |
| `TRACKER_URL`, `TRACKER_INTERVAL_MS` | Where the live tracker asks for the position, and how often |
| `PAR_WARN_FRACTION` | How far through the par time the level time turns orange (0.75 = three quarters) |
| `TRACKER_HELP_URL` | The "How to set it up" link in the tracker box |

<details>
<summary>Getting the Steam section IDs</summary>

Open the Steam guide, press F12, go to the Console tab and run this. Then paste the output into `steamSectionIds`.

```js
var options = document.querySelectorAll('.rightbox_list_option');
var lines = [];
for (var i = 0; i < options.length; i++) {
    var text = options[i].textContent.trim();
    var match = text.match(/Episode (\d+) - Floor (\d+)/);
    if (match) {
        var floor = match[2];
        if (floor.length < 2) { floor = '0' + floor; }
        var id = options[i].id.replace('guideSectionSelection_', '');
        lines.push('"E' + match[1] + 'M' + floor + '": "' + id + '",');
    }
}
console.log(lines.join('\n'));
```

</details>

<details>
<summary>Optional: make Steam jump straight to the section</summary>

Steam does not always scroll to a section from the address alone. With a userscript manager such as Tampermonkey or Violentmonkey, this script makes the guide page jump to the right section when opened from this viewer:

```js
// ==UserScript==
// @name         Steam guide - jump to section from #id
// @match        https://steamcommunity.com/sharedfiles/filedetails/*
// @grant        none
// ==/UserScript==

function jumpToSection() {
    let sectionId;

    sectionId = window.location.hash.replace("#", "");
    if (/^\d+$/.test(sectionId)) {
        setTimeout(function () {
            SelectGuideSection(sectionId, "changeHash");
        }, 500);
    }
}

if (document.readyState === "complete") {
    jumpToSection();
} else {
    window.addEventListener("load", jumpToSection);
}
```

</details>

## Optional live tracker (ECWolf)

If you play with a patched [ECWolf](https://maniacsvault.net/ecwolf/), the page can show your position on the map while you play, plus your level time, kills, secrets and treasure, and mark the secret walls you have pushed. It is **off by default**. Nothing is sent anywhere: the page only talks to a small program running on your own computer.

You need your own copy of the game data. This project does not include any.

### 1. Patch and build ECWolf

The patch adds a small header to ECWolf's source and two hooks, one where the player is updated and one where a secret wall starts to move. Tested with ECWolf 1.4.2.

```
py tracker/apply_tracker_patch.py <path to the ECWolf source folder>
```

The script copies `tracker_export.h` into ECWolf's `src` folder, edits `src/g_shared/a_playerpawn.cpp` and `src/lnspec.cpp`, and keeps the originals as `.orig`. Running it twice is safe, and it also upgrades an older version of this patch. If ECWolf has changed too much for it to find the right place, it changes nothing and says so.

Then build ECWolf as normal. If you would rather not trust a downloaded exe, this is the way to get one you built yourself. Use a Release build and don't publish the `.pdb` files, because compiled programs can contain the folder paths of the machine that built them.

Run the patched ECWolf the way you normally run the game (from Steam, a shortcut, or the command line).

### 2. Run the tracker program

A web page can't read files on your computer, so a small Python program passes the position on. You need Python 3.7 or newer and nothing else.

```
py tracker/ecwolf_tracker.py            (Windows)
python3 tracker/ecwolf_tracker.py       (Linux, Mac)
```

The patched ECWolf writes its position to a fixed place in your own user folder, and the tracker reads it from there, so no path has to be typed:

- Windows: `%LOCALAPPDATA%\ECWolfTracker\position.json`
- Linux and Mac: `~/.cache/ecwolf-tracker/position.json`

Use `--file PATH` or the `ECWOLF_TRACKER_FILE` environment variable to use another place. `--fake` runs a pretend player so you can try the page without the game.

### 3. Turn it on

Open the site, open **Live GPS tracker (optional)** under the map and tick **Show where I am in ECWolf**. The ⓘ button explains each setting.

- **Switch to the level I'm on** follows you from level to level.
- **Calibrate** lines the dot up with the map picture. Press it, then click your exact spot on the map where the steps tell you to. Two clicks fit a normal top-down map. Three clicks fit any picture, including isometric views. Each map keeps its own calibration, and the standard maps share one.
- **Also show it on the other maps** puts the dot and the secret wall marks on route maps and guide maps too.
- **Pushed secret walls** marks walls you have pushed, including ones pushed before you loaded a saved game. Choose a filled square, a square inside the white outline, a hollow outline or a ring, in green or grey. With "snap" on, the page finds each white square in the map picture and recolours exactly that square. That needs the map picture's server to allow the page to read it, and the note under the setting says whether it worked.
- **Level time, kills, secrets and treasure** appear under the map, in a size and colour you choose. The time turns orange at three quarters of the par time and red once you pass it.

### On a phone or tablet

Play on your computer and start the tracker with:

```
py tracker/ecwolf_tracker.py --lan
```

It prints an address such as `http://192.168.x.x:8765/`. Open that on the phone (same Wi-Fi). The tracker serves the page itself from `index.html` (next to the script or one folder up), so the phone doesn't need to reach the website. Anyone on your network can see your position while `--lan` is on, so use it on a network you trust. Windows may ask about its firewall; allow private networks.

This shows a game running on your computer. It doesn't read a game running on the phone itself.

### Using the website version

The page asks `http://127.0.0.1:8765/position`. Your browser may ask permission to connect to a program on your computer. Allow it, or open `index.html` from the tracker's own address as above.

## Folder layout

```
index.html                       the whole map viewer
README.md
tracker/
  ecwolf_tracker.py              passes the position from ECWolf to the page
  tracker_export.h               writes the position file (goes into ECWolf's src folder)
  apply_tracker_patch.py         adds the hooks to the ECWolf source
```

## Privacy

- The page has no analytics, no cookies and no accounts.
- Your settings (open/closed sections, tracker choices, calibrations) are saved in your own browser's local storage. They are never sent anywhere.
- To show a level, your browser asks the Wolfenstein Wiki and speedrun.com for data, and loads map pictures from the wiki and Steam, and video thumbnails from YouTube, like any web page that uses them.
- Your game position and stats stay on your computer. The tracker program only accepts connections from your own computer unless you use `--lan`.

## Credits

- Level information: the [Wolfenstein Wiki](https://wolfenstein.fandom.com) (Fandom), which is generally licensed CC BY-SA.
- Speedrun records: [speedrun.com](https://www.speedrun.com/wolf3d).
- Extra maps: the Steam guide [Maps and secrets (episode 1..6)](https://steamcommunity.com/sharedfiles/filedetails/?id=1325446230) by Malice, based on maps (c) Christopher Long (LtCmdData), 2005.
- Episode 2 Floor 8 colour-coded maze map and tips: [RazorShader's Steam guide](https://steamcommunity.com/sharedfiles/filedetails/?id=631005106), with a tip from Zabla.
- Episode 4 Floor 2 secret wall warning: Viianixis sixinaiiV, from the comments on the Maps and secrets guide.
- Walkthrough videos are the ones linked from the wiki, from the Dosgamert YouTube channel.
- [ECWolf](https://maniacsvault.net/ecwolf/) is by Braden Obrzut and contributors. The files in `tracker/` only add to its source and don't include any of it; ECWolf's own licence applies to anything you build.
- The "Deathshead" heading font is by Iconian Fonts, free for non-commercial use.

This is an unofficial fan project. It isn't affiliated with or endorsed by id Software or Bethesda. Wolfenstein 3D is (c) id Software / Bethesda. The project contains none of the game's data. The wiki's text and images are community-contributed, so check the wiki's licence before reusing them elsewhere.
