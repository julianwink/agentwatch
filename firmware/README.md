# AgentWatch firmware (ESP32-S3 Super Mini + 1.9" ST7789 SPI)

Run from the repo root.

Build: `pio run -e supermini -d firmware`
Native model tests: `pio test -e native -d firmware`

## Wiring (8 wires, 1:1 along the Super Mini's right pin row)

Super Mini right row, top to bottom: `5V GND 3V3 13 12 11 10 9 8`. Display pins: `GND VCC SCL SDA RES DC CS BLK`.

| Display | Super Mini |
|---|---|
| GND | GND |
| VCC | 3V3 (not 5V) |
| SCL | 13 |
| SDA | 12 |
| RES | 11 |
| DC  | 10 |
| CS  | 9 |
| BLK | 8 |

Same order on both sides — the wires run straight, no crossings. Keep them short (< 5 cm).

## Hardware checklist

0. If the daemon runs on this Mac, stop it first (it holds the port):
   `launchctl bootout gui/$(id -u)/io.github.julianwink.agentwatch`; afterwards start it again:
   `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.github.julianwink.agentwatch.plist`.
1. Flash: `pio run -e supermini -t upload -d firmware`
   No port? Hold BOOT, press RST, release BOOT, upload, then replug USB.
   The bare Super Mini can be flashed before the display is wired: the handshake in step 3 works without it.
2. Boot view: `AGENTWATCH` / `waiting for Mac`, landscape, USB on the left. After 10 s without data: QR code to the repo on the right.
   If upside down, change `setRotation(1)` to `3` in `src/main.cpp`. Colours wrong: flip `rgb_order` / `invert` in `src/lgfx_board.h`. Image shifted / garbage stripe at an edge: adjust `offset_x` (35) / `offset_y` (0) there.
3. Handshake: terminal A `cat /dev/cu.usbmodem*`, terminal B `printf '?\n' > /dev/cu.usbmodem*`
   -> `{"hello":"agentwatch","v":2,"docs":"https://github.com/julianwink/agentwatch"}`. The board must not reset when opening the port.
4. Views: send lines by hand (`printf '<line>\n' > /dev/cu.usbmodem*`) and compare with `mockup/agentwatch.html`.
   Send a line at least every 15 s or the screen goes OFFLINE.
   - Idle 2: `{"s":[{"n":"billing","st":"work","t":30},{"n":"my_project","st":"work","t":600}]}`
   - Idle 6 (ticker scrolls): `{"s":[{"n":"a","st":"work","t":5},{"n":"b","st":"work","t":70},{"n":"c","st":"work","t":4000},{"n":"d","st":"work","t":9},{"n":"e","st":"work","t":9},{"n":"f","st":"work","t":9}]}`
   - Perm (pulsing red bar): `{"s":[{"n":"billing","st":"perm","d":"Bash: npm run migrate","t":12},{"n":"web","st":"work","t":40}]}`
   - Done, fresh (shown large only while `t` < 120): `{"s":[{"n":"billing","st":"done","ti":"Invoice export","t":30},{"n":"web","st":"work","t":40}]}`
   - Done, older than 2 min (green dot in the list, no alert): `{"s":[{"n":"billing","st":"done","t":125},{"n":"web","st":"work","t":40}]}`
   - Question (orange, exclusive): `{"s":[{"n":"my_project","st":"ask","d":"Run install.sh now?","ti":"Release checklist","t":4},{"n":"web","st":"done","t":10}]}`
   - Titles in the list (two-line rows): `{"s":[{"n":"my_project","st":"work","ti":"Compare payment providers","t":30},{"n":"my_project","st":"work","ti":"Parse EXIF from photo uploads","t":600}]}`
   - Two waiting (rotates every 4 s, pager dots): `{"s":[{"n":"billing","st":"perm","d":"Bash: rm -rf build","t":3},{"n":"web","st":"done","t":65}]}`
   - 8 sessions with details (~600-900 B, tests the 2 KB RX buffer; expect the ticker to run with all 8 rows and no OFFLINE/late update; paste as one line): `{"s":[{"n":"billing-service","st":"perm","d":"Bash: npm run migrate --prod","t":12},{"n":"web-frontend","st":"work","d":"Edit: src/components/Header.tsx","t":40},{"n":"my_project","st":"work","d":"Read: docs/design.md","t":600},{"n":"home-automation","st":"done","d":"Bash: pytest -q","t":90},{"n":"display-fw","st":"work","d":"Write: firmware/src/main.cpp","t":5},{"n":"club-website","st":"work","d":"Grep: TODO","t":70},{"n":"radio-tools","st":"work","d":"WebFetch: example.com/docs","t":4000},{"n":"fitness-stats","st":"work","d":"Bash: python3 stats.py","t":9}]}`
     (First waiting session rotates in the alert view; a corrupted line would show stale data.)
   - Empty: `{"s":[]}`
   - Then stop sending: OFFLINE / `no signal from Mac` after 15 s.
5. Check: layout, colours, text positions, work dots breathing (3 s), perm bar pulsing (1.6 s), ticker 7 px/s seamless wrap.
