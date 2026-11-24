"""
apply_tracker_patch.py - adds the live-tracker hook to an ECWolf source folder.

It does two things:
  1. copies tracker_export.h (from the folder this script is in) into ECWolf's src folder
  2. adds an #include and one call to src/g_shared/a_playerpawn.cpp, so ECWolf writes the
     player's position, level time, kills, secrets and treasure to a file ten times a second
     (an older patch is upgraded to this)
  3. adds an #include, a small scanner and one call to src/lnspec.cpp, where a secret wall starts
     to move, so the file also lists which secret walls have been pushed (also ones pushed before
     a saved game was loaded)

Run it on a fresh copy of the source after each ECWolf update, then build as usual:

    py apply_tracker_patch.py C:\\path\\to\\ECWolf

It is safe to run twice (it notices the patch is already there), it keeps a copy of the
original file as a_playerpawn.cpp.orig, and if ECWolf has changed so much that it can't
find the right place, it changes nothing and tells you.

Needs only Python 3.7 or newer.
"""

import os
import re
import shutil
import sys

HEADER_NAME = "tracker_export.h"
INCLUDE_LINE = '#include "tracker_export.h"'

# The call. It goes in APlayerPawn::Tick(), right after the player check.
# x and y are in 16.16 fixed point where one tile is 1 << TILESHIFT; angle is a
# 32-bit angle where the full circle is 2^32. The last six numbers are the level's
# kill, secret and treasure counts and totals.
CALL_TEXT = ("TrackerExport::Write(gamestate.mapname, (double)x/(double)(1<<TILESHIFT), (double)y/(double)(1<<TILESHIFT), "
             "(double)angle*(360.0/4294967296.0), gamestate.TimeCount, "
             "gamestate.killcount, gamestate.killtotal, gamestate.secretcount, gamestate.secrettotal, "
             "gamestate.treasurecount, gamestate.treasuretotal);")
HOOK_LINES = [
    "\t// Live tracker: tell the map viewer where the player is (see tracker_export.h)",
    "\tif(player->GetPlayerNum() == ConsolePlayer)",
    "\t\t" + CALL_TEXT,
]


def find_player_file(start):
    """Finds a_playerpawn.cpp given the ECWolf folder, its src folder, or the file itself."""
    if os.path.isfile(start):
        return start
    for sub in (os.path.join("src", "g_shared", "a_playerpawn.cpp"),
                os.path.join("g_shared", "a_playerpawn.cpp"),
                "a_playerpawn.cpp"):
        candidate = os.path.join(start, sub)
        if os.path.isfile(candidate):
            return candidate
    for folder, _dirs, files in os.walk(start):
        if "a_playerpawn.cpp" in files:
            return os.path.join(folder, "a_playerpawn.cpp")
    return None


SCANNER_BLOCK = """
// Live tracker: goes through the level's secret wall triggers and lists the tiles of the ones already
// used and the ones not used yet, so walls pushed before a saved game was loaded are known too
// (see tracker_export.h). 2 and 12 are Pushwall_Move and Pushwall_MoveNoStop (lnspecials.h).
static void TrackerScanSecretWalls(std::vector< std::pair<int, int> > &used, std::vector< std::pair<int, int> > &unused)
{
	if(!map)
		return;

	const unsigned int width = map->GetHeader().width;
	const unsigned int height = map->GetHeader().height;
	for(unsigned int y = 0;y < height;++y)
	{
		for(unsigned int x = 0;x < width;++x)
		{
			MapSpot spot = map->GetSpot(x, y, 0);
			for(unsigned int i = 0;i < spot->triggers.Size();++i)
			{
				const MapTrigger &trig = spot->triggers[i];
				if(trig.action == 2 || trig.action == 12)
				{
					if(trig.active)
						unused.push_back(std::make_pair((int)x, (int)y));
					else
						used.push_back(std::make_pair((int)x, (int)y));
				}
			}
		}
	}
}
static bool trackerScannerSet = (TrackerExport::SetScanner(&TrackerScanSecretWalls), true);

"""


def patch_lnspec_text(text):
    """Adds the include and one call to the place where a secret wall starts moving. Returns (new_text, done)."""
    newline = "\r\n" if "\r\n" in text else "\n"
    done = []

    if INCLUDE_LINE not in text:
        matches = list(re.finditer(r'^#include "thingdef/thingdef\.h"[ \t]*\r?\n', text, re.M))
        if not matches:
            matches = list(re.finditer(r'^#include "[^"\n]+"[ \t]*\r?\n', text, re.M))
        if not matches:
            raise ValueError("could not find the #include lines near the top of lnspec.cpp")
        end = matches[-1].end()
        text = text[:end] + INCLUDE_LINE + newline + text[end:]
        done.append("added " + INCLUDE_LINE + " to lnspec.cpp")

    if "TrackerScanSecretWalls" not in text:
        include_at = text.index(INCLUDE_LINE) + len(INCLUDE_LINE)
        include_end = text.index("\n", include_at) + 1
        block = SCANNER_BLOCK.replace("\n", newline)
        text = text[:include_end] + block + text[include_end:]
        done.append("added the secret wall scanner to lnspec.cpp (so walls pushed before a saved game was loaded are marked)")

    if "TrackerExport::PushwallStarted" not in text:
        match = re.search(r"EVPushwall\(MapSpot spot,.*?spot->pushDirection = MapTile::Side\(direction\);[ \t]*\r?\n", text, re.S)
        if not match:
            raise ValueError("could not find the EVPushwall constructor in lnspec.cpp. ECWolf has changed here, so the call "
                             "TrackerExport::PushwallStarted(spot->GetX(), spot->GetY()); has to be added by hand, at the end of that constructor")
        hook = ("\t\t\t// Live tracker: remember which secret walls have been pushed (see tracker_export.h)" + newline +
                "\t\t\tTrackerExport::PushwallStarted(spot->GetX(), spot->GetY());" + newline)
        text = text[:match.end()] + hook + text[match.end():]
        done.append("added the TrackerExport::PushwallStarted call to the secret wall code in lnspec.cpp")
    return text, done


def patch_text(text):
    """Returns (new_text, list_of_what_was_done) or raises ValueError saying what is missing."""
    newline = "\r\n" if "\r\n" in text else "\n"
    done = []

    # 1. the include, after the last #include "..." line that comes before the C++ library ones
    if INCLUDE_LINE not in text:
        matches = list(re.finditer(r'^#include "wl_play\.h"[ \t]*\r?\n', text, re.M))
        if not matches:
            matches = list(re.finditer(r'^#include "[^"\n]+"[ \t]*\r?\n', text, re.M))
        if not matches:
            raise ValueError('could not find the #include lines near the top of a_playerpawn.cpp')
        end = matches[-1].end()
        text = text[:end] + INCLUDE_LINE + newline + text[end:]
        done.append("added " + INCLUDE_LINE)

    # 2a. an older patch (position only) gets the longer call, so the counts are sent too
    if "TrackerExport::Write" in text and "gamestate.killcount" not in text:
        upgraded, count = re.subn(r"TrackerExport::Write\([^;]*\);", lambda _m: CALL_TEXT, text, count=1)
        if count == 1:
            text = upgraded
            done.append("upgraded the TrackerExport::Write call to also send time, kills, secrets and treasure")

    # 2b. the call, right after "if(!player) return;" in APlayerPawn::Tick()
    if "TrackerExport::Write" not in text:
        pattern = re.compile(
            r"(void[ \t]+APlayerPawn::Tick[ \t]*\([ \t]*\)[ \t]*\r?\n[ \t]*\{[ \t]*\r?\n"
            r"[ \t]*Super::Tick\(\);[ \t]*\r?\n"
            r"[ \t]*if[ \t]*\([ \t]*!player[ \t]*\)[ \t]*\r?\n"
            r"[ \t]*return;[ \t]*\r?\n)")
        match = pattern.search(text)
        if not match:
            raise ValueError("could not find APlayerPawn::Tick() with its 'Super::Tick(); if(!player) return;' start. "
                             "ECWolf has changed here, so the call has to be added by hand")
        hook = newline + newline.join(HOOK_LINES) + newline
        text = text[:match.end()] + hook + text[match.end():]
        done.append("added the TrackerExport::Write call to APlayerPawn::Tick()")
    return text, done


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2

    here = os.path.dirname(os.path.abspath(__file__))
    header_source = os.path.join(here, HEADER_NAME)
    if not os.path.isfile(header_source):
        print("Can't find %s next to this script." % HEADER_NAME)
        return 1

    player_file = find_player_file(sys.argv[1])
    if player_file is None:
        print("Can't find a_playerpawn.cpp under %s. Give the path of the ECWolf folder." % sys.argv[1])
        return 1

    with open(player_file, "rb") as handle:
        original = handle.read().decode("utf-8")

    try:
        new_text, done = patch_text(original)
    except ValueError as error:
        print("Nothing was changed: " + str(error) + ".")
        return 1

    # the header goes in ECWolf's src folder: two levels up from src/g_shared/a_playerpawn.cpp
    src_folder = os.path.dirname(os.path.dirname(player_file)) if os.path.basename(os.path.dirname(player_file)) == "g_shared" else os.path.dirname(player_file)
    header_target = os.path.join(src_folder, HEADER_NAME)
    header_changed = (not os.path.isfile(header_target)) or open(header_target, "rb").read() != open(header_source, "rb").read()
    if header_changed:
        shutil.copyfile(header_source, header_target)
        done.insert(0, "copied %s to %s" % (HEADER_NAME, src_folder))

    if new_text != original:
        backup = player_file + ".orig"
        if not os.path.exists(backup):
            shutil.copyfile(player_file, backup)
        with open(player_file, "wb") as handle:
            handle.write(new_text.encode("utf-8"))

    # the secret wall hook: src/lnspec.cpp, next to the header
    lnspec_file = os.path.join(src_folder, "lnspec.cpp")
    if os.path.isfile(lnspec_file):
        with open(lnspec_file, "rb") as handle:
            ln_original = handle.read().decode("utf-8")
        try:
            ln_text, ln_done = patch_lnspec_text(ln_original)
            if ln_text != ln_original:
                ln_backup = lnspec_file + ".orig"
                if not os.path.exists(ln_backup):
                    shutil.copyfile(lnspec_file, ln_backup)
                with open(lnspec_file, "wb") as handle:
                    handle.write(ln_text.encode("utf-8"))
            done.extend(ln_done)
        except ValueError as error:
            print("The position part was patched, but marking secret walls was not: " + str(error) + ".")
    else:
        print("Couldn't find lnspec.cpp in %s, so pushed secret walls won't be marked on the map." % src_folder)

    if done:
        print("Done:")
        for line in done:
            print("  - " + line)
        print("Now build ECWolf as usual.")
    else:
        print("Already patched. Nothing to do.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
