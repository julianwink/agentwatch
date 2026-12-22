# AgentWatch

A tiny USB display that sits on your MacBook lid and shows what your AI coding
CLI sessions are doing: which ones are working, which one needs your approval or
has a question for you, and which ones are done and waiting for your next prompt.

<p>
  <img src="docs/img/case-assembled.png" alt="AgentWatch case clipped onto a MacBook lid" height="300">
  <img src="docs/img/case-exploded.png" alt="Exploded view: display, ESP32-S3 Super Mini, case, sliding cover" height="300">
</p>

Rotatable 3D model: open [`case/agentwatch_case.stl`](case/agentwatch_case.stl) on GitHub.

Supported today: **Claude Code** (via its hooks). Gemini CLI and OpenAI Codex CLI
adapters are planned — the device and daemon are agent-agnostic.

## How it works

```
CLI hooks ──> session files ──> Mac daemon (Python, launchd) ──USB serial──> ESP32-S3 + 1.9" TFT
(per session)  ~/.agentwatch/      - reads/prunes sessions                     - draws the screen
               sessions/<id>.json  - one JSON line on change + every 5 s       - OFFLINE after 15 s
                                   - reports Mac display sleep                 - backlight off when
                                                                                 Mac screen sleeps or
                                                                                 5 min without data
```

USB carries power and data. Nothing leaves your Mac; no network, no API keys.

### Screen

| State | What you see |
|---|---|
| All working | Big session count, list of sessions: session title on top, repo + age below. Scrolls slowly (7 px/s) with 5+ sessions |
| Needs approval | Red pulsing bar, `NEEDS APPROVAL`, session title, repo. Stays until you approve |
| Question | Orange pulsing bar, `QUESTION` (agent asked you something). Stays until answered |
| Done | Green bar, `DONE` — only for the first 2 min, then a green dot in the list |
| Several waiting | Rotate every 4 s, dots show position. Approval/question always beat done |
| No session | `0 — no Claude session` |
| Not set up | `waiting for Mac`, after 10 s plus a QR code to this README (install command below) |
| Offline | `OFFLINE — no signal from Mac` after 15 s without data |
| Dark | Backlight off while the Mac display sleeps, or after 5 min without data |

Session title = the terminal tab title Claude Code generates (`ai-title`, or your
`/rename`), read from the session transcript.

## Hardware (~15 €)

- ESP32-S3 Super Mini (ESP32-S3FH4R2, 4 MB flash, native USB-C)
- 1.9" IPS ST7789 SPI module, 170×320, pins `GND VCC SCL SDA RES DC CS BLK`
- Optional 3D-printed lid clip: `case/`

### Wiring

Straight along the Super Mini's right pin row (USB-C up, chip facing you:
`5V GND 3V3 13 12 11 10 9 8`). Skip the 5V pin.

| Display | Super Mini | Function |
|---|---|---|
| GND | GND | ground |
| VCC | **3V3 (not 5V)** | supply |
| SCL | GPIO 13 | SPI clock |
| SDA | GPIO 12 | SPI MOSI |
| RES | GPIO 11 | reset |
| DC | GPIO 10 | data/command |
| CS | GPIO 9 | chip select |
| BLK | GPIO 8 | backlight PWM |

Visual diagram: open `mockup/agentwatch.html` in a browser.
Brightness flickers when you touch the wires → loose contact (usually BLK); solder it.

## Install

Requirements: macOS, Xcode Command Line Tools (`/usr/bin/python3`), PlatformIO.

```bash
# 1. Firmware
pio run -e supermini -t upload -d firmware
# 2. Mac side: hooks in ~/.claude/settings.json (backup is made), daemon as LaunchAgent
bash mac/install.sh
```

### Using the device on another Mac

The device does not work by just plugging it in. The firmware only draws what
it receives over USB; the hooks and the daemon live on the Mac, per machine.
On a Mac where they are missing, the display stays on `waiting for Mac`.

Set the Mac side up once on every Mac you plug the device into (no re-flashing
needed). After 10 s without data the display shows a QR code to this page.
The device carries the Mac scripts itself, so you do not need to clone the
repo; run this in Terminal:

```bash
python3 -c "import glob,tty;f=open(glob.glob('/dev/cu.usbm*')[0],'r+b',0);tty.setraw(f);f.write(b'install\n');exec(f.readline())"
```

It sends `install` to the device, receives the scripts that match the flashed
firmware and runs their `install.sh` (same result as step 2 above). With more
than one `/dev/cu.usbmodem*` device attached, replace the `glob...[0]` part by
the port path in quotes. Alternative with the repo: `bash mac/install.sh`.

Claude sessions that are already open show up after their next hook event
(next prompt or tool call).

Uninstall: `bash ~/.agentwatch/uninstall.sh` (`--purge` also deletes `~/.agentwatch`).
Re-flashing while the daemon runs: stop it first, it holds the serial port:

```bash
launchctl bootout gui/$(id -u)/io.github.julianwink.agentwatch
pio run -e supermini -t upload -d firmware
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.github.julianwink.agentwatch.plist
```

Tests: `python3 -m unittest discover -s mac/tests` and `pio test -e native -d firmware`.

## Serial protocol (115200 baud, USB CDC, one JSON line per message)

Mac → device:

```json
{"s":[{"n":"api-service","st":"perm","ti":"Migration to Postgres 17","t":720},
      {"n":"web","st":"work","t":180}],"off":1}
```

- `n` repo name (≤ 24), `st` ∈ `work|done|perm|ask`, `ti` title (≤ 52, longer ends in `...`, optional),
  `d` detail (optional, not shown), `t` seconds in state
- `off: 1` = Mac display asleep → backlight off
- ASCII only, ≤ 1536 bytes per line, max 8 sessions

Commands to the device:

| Send | Reply |
|---|---|
| `?` | `{"hello":"agentwatch","v":2,"docs":"https://github.com/julianwink/agentwatch"}` |
| `help` | this README as plain text, ends with a line `--- end ---` |
| `install` | the Mac side: line 1 is a Python statement (`mac/bootstrap.py`, expects the open port as `f`), then a tar.gz of `mac/aw_*.py`, `install.sh`, `uninstall.sh` and the plist as base64 lines, then a line `--- end ---` |

## For AI assistants

If you found this device on a USB port (`/dev/cu.usbmodem*`, Espressif USB JTAG/serial):
open the port at 115200 baud, send `?\n` to identify it and `help\n` to read this
document. If the display shows `waiting for Mac` and no daemon is installed, the
Mac side is missing: run the one-liner from "Using the device on another Mac"
(it changes `~/.claude/settings.json` and adds a LaunchAgent, so ask the user first).
Do not send other data while the AgentWatch daemon is running
(`launchctl print gui/$(id -u)/io.github.julianwink.agentwatch`) — it owns the port;
stop it first. Opening the port may reset the board (normal).
Files: hooks write `~/.agentwatch/sessions/<id>.json`; daemon log `~/.agentwatch/daemon.log`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Upload: no port | Hold BOOT, press RST, release BOOT, upload, replug |
| Image shifted / wrong colours | `offset_x` / `invert` / `rgb_order` in `firmware/src/lgfx_board.h` |
| Stays `waiting for Mac` | New Mac? Run the install command once (see "Using the device on another Mac"). Otherwise: daemon running? `~/.agentwatch/daemon.log` |
| Dead session stays listed | Session file needs a `pid`; it is backfilled on the next hook event |

## License

MIT — see `LICENSE`. Use and modify freely; keep the copyright notice (credit
the author).
