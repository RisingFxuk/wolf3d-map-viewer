"""
ecwolf_tracker.py - passes the player's position from ECWolf to the map viewer web page.

A patched ECWolf writes its position, level time and kill/secret/treasure counts to a small
file in your own user folder (see tracker_export.h). This program reads that file and serves
it, by default on this computer only, at http://127.0.0.1:8765/position, which the web page asks
about ten times a second.

To start it: double-click this file, or run  py ecwolf_tracker.py  (Windows)  or
python3 ecwolf_tracker.py  (Linux/Mac). No path needs typing: ECWolf and this program both use
the same place in your user folder (Windows: %LOCALAPPDATA%\\ECWolfTracker\\position.json).

To see the map on a phone or tablet on the same Wi-Fi while you play on this computer:
    py ecwolf_tracker.py --lan
It then prints an address to open on the phone. For that, keep a copy of the map viewer's
index.html in the same folder as this script (or one folder up): the tracker then serves the page
itself too.

Other choices:
    --file PATH      read the position from another file
    --port 8766      use another port
    --page PATH      the map viewer page to serve (default: index.html next to this script, or one folder up)

To try the web page without the game, use a pretend player instead:
    py ecwolf_tracker.py --fake                 (walks round a loop on map MAP15)
    py ecwolf_tracker.py --fake --at 10,10,90   (stands still at tile 10,10 facing north)

Press Ctrl+C to stop. Needs only Python 3.7 or newer; nothing to install.
"""

import argparse
import json
import math
import os
import re
import socket
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# ---------------------------------------------------------------------------
# Where the position file is. The patched ECWolf uses the same rule (tracker_export.h).
# ---------------------------------------------------------------------------
def default_position_file():
    """ECWOLF_TRACKER_FILE if set, otherwise a fixed place in the user's own folder."""
    from_environment = os.environ.get("ECWOLF_TRACKER_FILE")
    if from_environment:
        return from_environment
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return os.path.join(base, "ECWolfTracker", "position.json")
    else:
        home = os.path.expanduser("~")
        if home and home != "~":
            return os.path.join(home, ".cache", "ecwolf-tracker", "position.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ecwolf_position.json")


def choose_position_file():
    """The default file, or the older place next to this script if that is the only one that exists."""
    wanted = default_position_file()
    older = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ecwolf_position.json")
    if not os.path.exists(wanted) and os.path.exists(older):
        return older
    return wanted


# ---------------------------------------------------------------------------
# Where the position comes from
# ---------------------------------------------------------------------------
# the extra numbers the newer patch sends: level time in tics, then counts and totals
STAT_KEYS = ("tics", "kills", "killTotal", "secrets", "secretTotal", "treasure", "treasureTotal")


class FilePosition:
    """Reads the file the patched ECWolf writes."""

    def __init__(self, path):
        self.path = path
        self.last_good = None      # the last position that read correctly
        self.last_good_mtime = 0.0

    def get(self):
        try:
            mtime = os.path.getmtime(self.path)
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.loads(handle.read())
            position = {
                "map": str(data["map"]),
                "x": float(data["x"]),
                "y": float(data["y"]),
                "angle": float(data["angle"]),
            }
            # older patches don't send these; the page copes without them
            for key in STAT_KEYS:
                if key in data:
                    position[key] = int(data[key])
            # the tiles of the secret walls pushed so far, if the patch sends them
            pushed = []
            if isinstance(data.get("pushed"), list):
                for pair in data["pushed"][:500]:
                    if isinstance(pair, list) and len(pair) == 2:
                        pushed.append([int(pair[0]), int(pair[1])])
                position["pushed"] = pushed
            self.last_good = position
            self.last_good_mtime = mtime
        except FileNotFoundError:
            if self.last_good is None:
                return {"ok": False, "reason": "waiting for ECWolf to write " + self.path}
        except (ValueError, KeyError, OSError):
            # the file was caught half-written, or isn't ours: keep the last good one
            if self.last_good is None:
                return {"ok": False, "reason": "the position file can't be read yet"}

        position = dict(self.last_good)
        position["ok"] = True
        position["age"] = round(max(0.0, time.time() - self.last_good_mtime), 3)
        return position


class FakePosition:
    """A pretend player, for testing the web page without the game."""

    # a rectangle walked clockwise, in tiles
    CORNERS = [(8.5, 8.5), (40.5, 8.5), (40.5, 40.5), (8.5, 40.5)]
    SPEED = 3.0   # tiles per second

    def __init__(self, map_name, still_at=None):
        self.map_name = map_name
        self.still_at = still_at
        self.start = time.time()

    def get(self):
        if self.still_at is not None:
            x, y, angle = self.still_at
        else:
            lengths = []
            for i, (x1, y1) in enumerate(self.CORNERS):
                x2, y2 = self.CORNERS[(i + 1) % len(self.CORNERS)]
                lengths.append(math.hypot(x2 - x1, y2 - y1))
            distance = ((time.time() - self.start) * self.SPEED) % sum(lengths)
            x = y = angle = 0.0
            for i, length in enumerate(lengths):
                if distance <= length:
                    x1, y1 = self.CORNERS[i]
                    x2, y2 = self.CORNERS[(i + 1) % len(self.CORNERS)]
                    t = distance / length
                    x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                    # 0 = east, 90 = north (up the map), counter-clockwise
                    angle = math.degrees(math.atan2(-(y2 - y1), (x2 - x1))) % 360
                    break
                distance -= length
        elapsed = time.time() - self.start
        return {"ok": True, "map": self.map_name, "x": round(x, 3), "y": round(y, 3),
                "angle": round(angle, 1), "age": 0.0,
                "tics": int(elapsed * 70),
                "kills": min(51, int(elapsed / 4)), "killTotal": 51,
                "secrets": min(4, int(elapsed / 25)), "secretTotal": 4,
                "treasure": min(60, int(elapsed / 2)), "treasureTotal": 60,
                # pretend secret walls get pushed one after another
                "pushed": [[10 + 3 * i, 12 + 2 * i] for i in range(min(8, int(elapsed / 6)))]}


# ---------------------------------------------------------------------------
# The little web server
# ---------------------------------------------------------------------------
def load_page(path):
    """The map viewer page, set up to ask this program for the position (same address it was loaded from)."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    return re.sub(r'var TRACKER_URL = "[^"]*";', 'var TRACKER_URL = "/position";', text, count=1).encode("utf-8")


def make_handler(source, page_path):
    class Handler(BaseHTTPRequestHandler):
        def _headers(self, status, content_type, length):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            # the page may be opened from a file or from a website: allow it to ask
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()

        def do_OPTIONS(self):
            self._headers(204, "text/plain", 0)

        def do_GET(self):
            if self.path.split("?")[0] == "/position":
                body = json.dumps(source.get()).encode("utf-8")
                self._headers(200, "application/json", len(body))
                self.wfile.write(body)
            elif self.path.split("?")[0] in ("/", "/index.html"):
                page = load_page(page_path)
                if page is None:
                    body = b"ecwolf_tracker.py is running. The position is at /position\nTo serve the map viewer here too, put index.html next to ecwolf_tracker.py (or use --page).\n"
                    self._headers(200, "text/plain; charset=utf-8", len(body))
                    self.wfile.write(body)
                else:
                    self._headers(200, "text/html; charset=utf-8", len(page))
                    self.wfile.write(page)
            else:
                body = b"Not found\n"
                self._headers(404, "text/plain; charset=utf-8", len(body))
                self.wfile.write(body)

        def log_message(self, *args):
            pass   # keep the window quiet: the page asks several times a second

    return Handler


def parse_at(text):
    try:
        x, y, angle = (float(part) for part in text.split(","))
        return x, y, angle
    except ValueError:
        raise argparse.ArgumentTypeError("use --at X,Y,ANGLE for example --at 10,10,90")


def find_lan_address():
    """This computer's address on the local network (no data is sent; it only asks the system which way out it would use)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return None
    finally:
        probe.close()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Passes ECWolf's player position to the map viewer web page.")
    parser.add_argument("--file", default=None,
                        help="the position file written by the patched ECWolf (default: the same place the patched ECWolf uses)")
    parser.add_argument("--port", type=int, default=8765, help="port to serve on (default 8765)")
    parser.add_argument("--lan", action="store_true",
                        help="also let other devices on your Wi-Fi connect (for a phone or tablet); by default only this computer can")
    # the page can sit next to this script or one folder up (as in the project's folder layout)
    default_page = os.path.join(here, "index.html")
    if not os.path.isfile(default_page) and os.path.isfile(os.path.join(here, "..", "index.html")):
        default_page = os.path.abspath(os.path.join(here, "..", "index.html"))
    parser.add_argument("--page", default=default_page,
                        help="the map viewer page to serve at / (default: index.html next to this script, or one folder up)")
    parser.add_argument("--fake", action="store_true", help="use a pretend player instead of the game")
    parser.add_argument("--map", default="MAP15", help="with --fake: the map the pretend player is on (default MAP15)")
    parser.add_argument("--at", type=parse_at, default=None, help="with --fake: stand still at X,Y,ANGLE")
    args = parser.parse_args()

    position_file = args.file if args.file else choose_position_file()
    source = FakePosition(args.map, args.at) if args.fake else FilePosition(position_file)
    try:
        # 127.0.0.1 means only this computer can connect; 0.0.0.0 means every device on the network
        server = ThreadingHTTPServer(("0.0.0.0" if args.lan else "127.0.0.1", args.port), make_handler(source, args.page))
    except OSError as error:
        print("Couldn't start on port %d (%s). Is it already running? Try --port 8766." % (args.port, error))
        sys.exit(1)

    print("Serving the position at http://127.0.0.1:%d/position" % args.port)
    print("Pretend player (no game needed)." if args.fake else "Reading: " + os.path.abspath(position_file))
    if os.path.isfile(args.page):
        print("The map viewer is also at http://127.0.0.1:%d/" % args.port)
    if args.lan:
        address = find_lan_address()
        if address and os.path.isfile(args.page):
            print("On a phone or tablet on the same Wi-Fi, open:  http://%s:%d/" % (address, args.port))
        elif address:
            print("Put index.html next to this script, then restart, so a phone can open the map viewer from here.")
        print("Anyone on your network can see your position while this is running; use --lan on a network you trust.")
        print("If Windows asks about the firewall, allow it on private networks.")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
