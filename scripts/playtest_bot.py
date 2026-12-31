#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Automated playtest & soak-test bot for umoria-blood.

Pure Python 3 standard library. Two independent suites:

  --tui-playtest   Spawns ``umoria-blood --mode tui`` inside a real PTY (80x24),
                   parses the live ANSI screen (VT100 subset), and plays the game
                   autonomously: explores, fights adjacent monsters, picks up items,
                   takes downstairs, opens menus, saves mid-game, quits cleanly,
                   reloads with --load and verifies state continuity.

  --smoke          Runs the headless screenshot renderer for ascii/2d/3d with both
                   level generators across seeds and depths (including the Balrog
                   depth 50), decodes every PNG and checks header, dimensions, CRCs
                   and pixel variance, then validates --export-bloodshot output.

  --report PATH    Writes a Danish Markdown summary table of every run.

  --all            Runs both suites.

Usage (from the project root):
    python3 scripts/playtest_bot.py --all --report /tmp/playtest_report.md
"""

import argparse
import fcntl
import hashlib
import os
import pty
import random
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time
import zlib
from pathlib import Path

# --------------------------------------------------------------------------- paths

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_BINARY = PROJECT_ROOT / "umoria-blood"

SMOKE_DIR = Path("/tmp/bot_smoke")
TUI_SAVE_PATH = "/tmp/bot_save.txt"

# --------------------------------------------------------------------- screen model

ROWS = 24
COLS = 80
SIDEBAR = 14
MAP_ROWS = ROWS - 2          # 22
MAP_COLS = COLS - SIDEBAR    # 66

DEFAULT_FG = (200, 200, 200)
C_WHITE = (255, 255, 255)
C_YELLOW = (255, 230, 80)

# Colors the ASCII renderer gives monsters (see render_ascii/ascii.blood).
MONSTER_COLORS = {
    (110, 220, 110),   # c_green
    (255, 160, 60),    # c_orange
    (255, 80, 80),     # c_red
    (225, 110, 225),   # c_magenta
}

# Screen positions are (row, column), with rows increasing south.
DIRS_8 = [
    (0, 1, "l"), (1, 0, "j"), (0, -1, "h"), (-1, 0, "k"),
    (-1, 1, "u"), (-1, -1, "y"), (1, 1, "n"), (1, -1, "b"),
]
KEY_FOR_DELTA = {(dr, dc): key for dr, dc, key in DIRS_8}


class Screen:
    """A tiny VT100 subset emulator: enough for umoria-blood's TUI frames."""

    def __init__(self, rows=ROWS, cols=COLS):
        self.rows = rows
        self.cols = cols
        self.grid = [[(" ", DEFAULT_FG) for _ in range(cols)] for _ in range(rows)]
        self.row = 0
        self.col = 0
        self.fg = DEFAULT_FG
        self.frames = 0
        self._state = "ground"
        self._csi = bytearray()
        self._frame_started = False

    def clear(self):
        self.grid = [[(" ", DEFAULT_FG) for _ in range(self.cols)] for _ in range(self.rows)]

    def feed(self, data):
        for b in data:
            self._byte(b)

    def _byte(self, b):
        state = self._state
        if state == "ground":
            if b == 27:
                self._state = "esc"
            elif b == 13:
                self.col = 0
            elif b == 10:
                self.row += 1
                if self.row >= self.rows:
                    self.grid.pop(0)
                    self.grid.append([(" ", DEFAULT_FG) for _ in range(self.cols)])
                    self.row = self.rows - 1
            elif b == 8:
                if self.col > 0:
                    self.col -= 1
            elif 32 <= b <= 126:
                if self.row < self.rows and self.col < self.cols:
                    self.grid[self.row][self.col] = (chr(b), self.fg)
                if self.col < self.cols:
                    self.col += 1
            # other control bytes ignored
        elif state == "esc":
            if b == ord("["):
                self._csi = bytearray()
                self._state = "csi"
            elif b == ord("]"):
                self._state = "osc"
            elif b in (ord("("), ord(")"), ord("#"), ord("%")):
                self._state = "skip1"
            else:
                self._state = "ground"
        elif state == "skip1":
            self._state = "ground"
        elif state == "osc":
            if b == 7:
                self._state = "ground"
            elif b == 27:
                self._state = "osc_esc"
        elif state == "osc_esc":
            self._state = "ground" if b == ord("\\") else "osc"
        elif state == "csi":
            if 0x40 <= b <= 0x7E:
                self._csi_final(chr(b), bytes(self._csi).decode("ascii", "ignore"))
                self._state = "ground"
            else:
                self._csi.append(b)
                if len(self._csi) > 64:
                    self._state = "ground"

    def _csi_final(self, final, params):
        if final in ("H", "f"):
            if params.startswith("?"):
                return
            parts = params.split(";") if params else []
            r = 1
            c = 1
            try:
                if len(parts) >= 1 and parts[0]:
                    r = int(parts[0])
                if len(parts) >= 2 and parts[1]:
                    c = int(parts[1])
            except ValueError:
                r, c = 1, 1
            self.row = min(max(r - 1, 0), self.rows - 1)
            self.col = min(max(c - 1, 0), self.cols - 1)
            if final == "H" and not params:
                self._frame_started = True
        elif final == "J":
            if params in ("2", "3"):
                self.clear()
        elif final == "K":
            if 0 <= self.row < self.rows:
                for c in range(self.col, self.cols):
                    self.grid[self.row][c] = (" ", DEFAULT_FG)
        elif final == "m":
            self._apply_sgr(params)
            if self._frame_started and params == "0" and self.row == self.rows - 1 and self.col == self.cols:
                self.frames += 1
                self._frame_started = False
        elif final == "A":
            n = self._num(params, 1)
            self.row = max(0, self.row - n)
        elif final == "B":
            n = self._num(params, 1)
            self.row = min(self.rows - 1, self.row + n)
        elif final == "C":
            n = self._num(params, 1)
            self.col = min(self.cols - 1, self.col + n)
        elif final == "D":
            n = self._num(params, 1)
            self.col = max(0, self.col - n)
        # other CSI finals (h, l, ...) ignored

    @staticmethod
    def _num(params, default):
        try:
            return int(params.split(";")[0]) if params else default
        except ValueError:
            return default

    def _apply_sgr(self, params):
        if not params:
            self.fg = DEFAULT_FG
            return
        parts = params.split(";")
        i = 0
        while i < len(parts):
            p = parts[i]
            try:
                v = int(p) if p else 0
            except ValueError:
                i += 1
                continue
            if v == 0:
                self.fg = DEFAULT_FG
                i += 1
            elif v == 38 and i + 1 < len(parts) and parts[i + 1] == "2" and i + 4 < len(parts):
                try:
                    self.fg = (int(parts[i + 2]), int(parts[i + 3]), int(parts[i + 4]))
                except ValueError:
                    pass
                i += 5
            elif v == 48 and i + 1 < len(parts) and parts[i + 1] == "2" and i + 4 < len(parts):
                i += 5
            elif v == 38 and i + 1 < len(parts) and parts[i + 1] == "5" and i + 2 < len(parts):
                i += 3
            elif v == 48 and i + 1 < len(parts) and parts[i + 1] == "5" and i + 2 < len(parts):
                i += 3
            elif v in (38, 48):
                i += 1
            else:
                i += 1

    def row_text(self, r):
        return "".join(ch for ch, _ in self.grid[r]).rstrip()

    def cell(self, r, c):
        return self.grid[r][c]

    def render_text(self):
        return "\n".join(self.row_text(r) for r in range(self.rows))


# --------------------------------------------------------------------- PTY session

class TuiSession:
    def __init__(self, binary, args, cwd, timeout=6.0):
        self.binary = str(binary)
        self.args = [str(a) for a in args]
        self.cwd = str(cwd)
        self.screen = Screen()
        self.raw = bytearray()
        self.eof = False
        self.exit_status = None
        self.master = None
        self.pid = None
        self._spawn()
        self.pump_until(lambda: self.screen.frames >= 1, timeout=timeout, idle=0)

    def _spawn(self):
        master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        except OSError:
            pass
        pid = os.fork()
        if pid == 0:
            try:
                os.setsid()
                try:
                    fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
                except OSError:
                    pass
                os.dup2(slave, 0)
                os.dup2(slave, 1)
                os.dup2(slave, 2)
                if slave > 2:
                    os.close(slave)
                os.close(master)
                os.chdir(self.cwd)
                os.execv(self.binary, [self.binary] + self.args)
            except Exception:
                os._exit(127)
        os.close(slave)
        try:
            os.set_blocking(master, False)
        except OSError:
            pass
        self.master = master
        self.pid = pid

    def _reap(self):
        if self.exit_status is not None or self.pid is None:
            return
        try:
            p, st = os.waitpid(self.pid, os.WNOHANG)
        except ChildProcessError:
            self.exit_status = -999
            return
        if p == self.pid:
            if os.WIFEXITED(st):
                self.exit_status = os.WEXITSTATUS(st)
            elif os.WIFSIGNALED(st):
                self.exit_status = -os.WTERMSIG(st)
            else:
                self.exit_status = -1

    def _read(self, wait):
        if self.eof:
            return False
        try:
            r, _, _ = select.select([self.master], [], [], max(0.0, wait))
        except (OSError, ValueError):
            self.eof = True
            return False
        if not r:
            return False
        try:
            chunk = os.read(self.master, 65536)
        except (BlockingIOError, InterruptedError):
            return False
        except OSError:
            self.eof = True
            self._reap()
            return False
        if not chunk:
            self.eof = True
            self._reap()
            return False
        self.raw.extend(chunk)
        if len(self.raw) > 4_000_000:
            del self.raw[: len(self.raw) - 2_000_000]
        self.screen.feed(chunk)
        return True

    def pump_until(self, until, timeout=1.0, idle=0.015):
        deadline = time.monotonic() + timeout
        last_data = time.monotonic()
        got_any = False
        while time.monotonic() < deadline:
            if self.exit_status is not None:
                break
            if self.eof:
                self._reap()
                if self.exit_status is not None:
                    break
                # Child closed the pty but has not been reaped yet.
                self._drain_after_eof()
                if self.exit_status is not None:
                    break
            if self._read(0.008):
                last_data = time.monotonic()
                got_any = True
                self._reap()
                if idle == 0 and until():
                    break
                continue
            if got_any and until() and (time.monotonic() - last_data) >= idle:
                break
            if self.eof:
                self._reap()
                if self.exit_status is not None:
                    break
                time.sleep(0.002)
        return until()

    def _drain_after_eof(self):
        # waitpid again after EOF gives the child a moment to finish exiting
        for _ in range(20):
            self._reap()
            if self.exit_status is not None:
                return
            time.sleep(0.002)

    def send(self, keys, timeout=1.5, expect_redraw=True):
        if isinstance(keys, str):
            keys = keys.encode("ascii")
        if self.exit_status is not None or self.eof:
            return False
        prev = self.screen.frames
        try:
            os.write(self.master, keys)
        except OSError:
            self._reap()
            return False
        if not expect_redraw:
            self.pump_until(lambda: False, timeout=0.05, idle=0.01)
            self._reap()
            return False
        ok = self.pump_until(lambda: self.screen.frames > prev, timeout=timeout, idle=0)
        self._reap()
        return ok

    def wait_exit(self, timeout=3.0):
        if self.exit_status is None:
            self.pump_until(lambda: self.exit_status is not None, timeout=timeout, idle=0.01)
            self._reap()
        return self.exit_status

    def leave_screen_seen(self):
        return b"\x1b[?1049l" in bytes(self.raw[-200:])

    def close(self):
        if self.pid is not None and self.exit_status is None:
            self._reap()
        if self.pid is not None and self.exit_status is None:
            try:
                os.kill(self.pid, signal.SIGTERM)
            except OSError:
                pass
            deadline = time.monotonic() + 0.3
            while time.monotonic() < deadline:
                self._reap()
                if self.exit_status is not None:
                    break
                try:
                    self._read(0.01)
                except Exception:
                    pass
        if self.pid is not None and self.exit_status is None:
            try:
                os.kill(self.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                os.waitpid(self.pid, 0)
            except OSError:
                pass
            if self.exit_status is None:
                self.exit_status = -9
        if self.master is not None:
            try:
                os.close(self.master)
            except OSError:
                pass
            self.master = None


# --------------------------------------------------------------------- screen parse

def classify_cell(ch, fg):
    if ch == "@":
        return "player"
    if ch in "#%:":
        return "wall"
    if ch == " ":
        return "unknown"
    if (ch.isalpha() or ch in ",$") and fg in MONSTER_COLORS:
        return "monster"
    if ch == ">":
        return "down_stair"
    if ch == "<":
        return "up_stair"
    if ch == "^":
        return "trap"
    if ch in ".'":
        return "floor"
    if ch == "+":
        return "door"
    # Other visible symbols can be items, chests or gold.
    return "item"


def parse_screen(screen):
    rows = [screen.row_text(r) for r in range(screen.rows)]
    row0 = rows[0].strip()
    joined = "\n".join(rows)
    footer = rows[ROWS - 2][SIDEBAR:].strip() if ROWS >= 2 else ""
    right1 = rows[1][SIDEBAR:].strip() if ROWS > 1 else ""

    kind = "playing"
    if "Press any key to begin" in joined or "The Dungeons of Moria" in joined:
        kind = "title"
    elif "TOTAL WINNER" in joined:
        kind = "victory"
    elif "Killed by" in joined or "Died at" in joined:
        kind = "death"
    elif row0.startswith("Really quit"):
        kind = "quit_confirm"
    elif "Which direction?" in row0:
        kind = "dir_prompt"
    elif row0.startswith("Which item?"):
        kind = "item_prompt"
    elif right1.startswith("Inventory ("):
        kind = "inventory"
    elif right1.startswith("Equipment"):
        kind = "equipment"
    elif right1.startswith("Commands"):
        kind = "help"
    elif right1.startswith("Message history"):
        kind = "messages"
    elif right1.startswith("Spell book"):
        kind = "spell_list"
    elif right1.startswith("Options"):
        kind = "options"
    elif right1.startswith("Monster recall"):
        kind = "recall"
    elif rows[1].strip().startswith("Name  :"):
        kind = "sheet"

    def search_row(row, pattern):
        if row is None or row < 0 or row >= len(rows):
            return None
        m = re.search(pattern, rows[row])
        return m

    hp = max_hp = mana = max_mana = level = exp = gold = ac = depth = None
    name = rows[1][:SIDEBAR].strip() if ROWS > 1 else ""
    m = search_row(17, r"HP\s+(\d+)/(\d+)")
    if m:
        hp, max_hp = int(m.group(1)), int(m.group(2))
    m = search_row(18, r"MANA\s+(\d+)/(\d+)")
    if m:
        mana, max_mana = int(m.group(1)), int(m.group(2))
    m = search_row(12, r"LEV\s+(-?\d+)")
    if m:
        level = int(m.group(1))
    m = search_row(13, r"EXP\s+(-?\d+)")
    if m:
        exp = int(m.group(1))
    m = search_row(14, r"AU\s+(-?\d+)")
    if m:
        gold = int(m.group(1))
    m = search_row(16, r"AC\s+(-?\d+)")
    if m:
        ac = int(m.group(1))
    depth_row = rows[21][:SIDEBAR] if ROWS > 21 else ""
    if "Town" in depth_row:
        depth = 0
    else:
        m = re.search(r"(\d+)\s*ft", depth_row)
        if m:
            depth = int(m.group(1)) // 50

    map_cells = []
    player = None
    at_count = 0
    if kind == "playing":
        for r in range(1, ROWS - 1):
            mr = r - 1
            line = []
            for c in range(SIDEBAR, COLS):
                ch, fg = screen.cell(r, c)
                line.append((ch, fg))
                if ch == "@":
                    at_count += 1
                    player = (mr, c - SIDEBAR)
            map_cells.append(line)
    else:
        map_cells = [[(" ", DEFAULT_FG) for _ in range(MAP_COLS)] for _ in range(MAP_ROWS)]

    result = {
        "kind": kind,
        "rows": rows,
        "row0": row0,
        "message": row0,
        "footer": footer,
        "name": name,
        "hp": hp,
        "max_hp": max_hp,
        "mana": mana,
        "max_mana": max_mana,
        "level": level,
        "exp": exp,
        "gold": gold,
        "ac": ac,
        "depth": depth,
        "player": player,
        "at_count": at_count,
        "map": map_cells,
        "raw_text": joined,
    }

    if kind == "death":
        def find(pattern):
            m = re.search(pattern, joined)
            return m.group(1).strip() if m else None
        result["death_level"] = find(r"Level\s*:\s*(-?\d+)")
        result["death_exp"] = find(r"(-?\d+)\s+Exp")
        result["death_gold"] = find(r"(-?\d+)\s+Au")
        result["death_depth_text"] = find(r"Died at\s+([^\n]+)")
        m = re.search(r"Killed by\s*\n\s*(.+)", joined)
        result["killed_by"] = m.group(1).strip() if m else None
    return result


# ------------------------------------------------------------------ save file parse

def _sv_unescape(s):
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(s):
            break
        nxt = s[i]
        out.append({"\\": "\\", "n": "\n", "r": "\r", "p": "|"}.get(nxt, nxt))
        i += 1
    return "".join(out)


def parse_save_file(path):
    info = {"ok": False, "error": None, "path": str(path), "exists": False}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        info["error"] = f"kunne ikke læse gemmefil: {exc}"
        return info
    info["exists"] = True
    info["size"] = len(text.encode("utf-8"))
    info["hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    fields = {}
    items = []
    stock_count = 0
    spell_order = []
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key == "item":
            items.append(value)
        elif key == "stock":
            stock_count += 1
        elif key == "spell":
            spell_order.append(value)
        else:
            fields.setdefault(key, value)
    try:
        if fields.get("umoria-save") != "1":
            raise ValueError("mangler umoria-save=1")
        if fields.get("end") != "1":
            raise ValueError("mangler end=1")
        ints = lambda k: [int(x) for x in fields[k].split(",")]
        hp = ints("hp")
        mana = ints("mana")
        exp = ints("exp")
        timers = ints("timers")
        spell_state = ints("spells")
        light_fuel = {}
        packed_light = 0
        safe_food = 0
        safe_food_slots = {}
        packed_nutrition = 0
        travel_food = False
        pack_slots_used = 0
        disposable_pack_slots = []
        tactical_items = {}
        tactical_counts = {}
        gear = {}
        first_unknown = None
        prayer_books = {}
        tactical_types = {
            (76, 104): "detect_potion", (70, 83): "detect_scroll", (70, 71): "phase_door",
            (70, 72): "teleport_scroll", (70, 73): "teleport_level_scroll",
            (80, 69): "cure_poison_food", (80, 82): "cure_poison_food", (76, 105): "slow_poison",
            (80, 92): "waybread",
            (80, 72): "cure_confusion_food",
            (76, 106): "neutralize_poison",
            (75, 81): "cure_critical_potion", (75, 82): "healing_potion",
            (77, 64): "oil_flask",
            (70, 66): "enchant_armor", (71, 96): "greater_enchant_armor",
            (70, 67): "identify_scroll",
            (70, 80): "trap_detection_scroll",
            (70, 76): "sleep_scroll",
            (70, 75): "mapping_scroll",
            (65, 9): "confuse_wand", (65, 8): "slow_wand",
            (71, 102): "word_of_recall",
            (75, 79): "cure_light_potion", (75, 80): "cure_serious_potion",
            (76, 98): "heroism_potion", (76, 99): "super_heroism_potion",
        }
        # The ASCII inventory shows these names even when the item has not
        # been identified. Leave hidden equipment bonuses and curses masked.
        tactical_labels = {
            "detect_potion": "Detect Invisible", "detect_scroll": "Detect Invisible",
            "phase_door": "Phase Door", "teleport_scroll": "Teleport",
            "teleport_level_scroll": "Teleport Level", "cure_poison_food": "Cure Poison",
            "slow_poison": "Slow Poison", "waybread": "Piece of Elvish Waybread",
            "cure_confusion_food": "Cure Confusion", "neutralize_poison": "Neutralize Poison",
            "cure_critical_potion": "Cure Critical Wounds", "healing_potion": "Healing",
            "oil_flask": "Flask of Oil", "identify_scroll": "Identify",
            "enchant_armor": "Enchant Armor", "greater_enchant_armor": "*Enchant Armor*",
            "trap_detection_scroll": "Trap Detection",
            "sleep_scroll": "Sleep Monster",
            "mapping_scroll": "Magic Mapping",
            "confuse_wand": "Confuse Monster", "slow_wand": "Slow Monster",
            "word_of_recall": "Word-of-Recall", "cure_light_potion": "Cure Light Wounds",
            "cure_serious_potion": "Cure Serious Wounds",
            "heroism_potion": "Heroism", "super_heroism_potion": "Super Heroism",
        }
        for item in items:
            slot, numbers, name, _ = item.split("|", 3)
            slot = int(slot)
            stats = [int(value) for value in numbers.split(",")]
            if len(stats) != 20:
                raise ValueError("ugyldigt antal genstandsfelter")
            name = _sv_unescape(name)
            tval = stats[1]
            if slot < 22:
                pack_slots_used += 1
                if 10 <= tval <= 13 or (tval == 15 and stats[5] <= 0):
                    disposable_pack_slots.append(slot)
            if slot < 22 and tval == 91:
                prayer_books[slot] = stats[4]
            if tval == 15:  # TV_LIGHT in the v1 save format.
                light_fuel[slot] = stats[5]
                if slot < 22:
                    packed_light += stats[5] * stats[7]
            label = name.removeprefix("& ").replace("~", "")
            if tval == 80 and 90 <= stats[2] <= 96:
                safe_food += stats[7]
                packed_nutrition += stats[5] * stats[7]
                travel_food |= stats[2] in (90, 92)
                if slot < 22:
                    safe_food_slots[slot] = label
            kind = tactical_types.get((tval, stats[2]))
            quantity = stats[5] if tval == 65 else stats[7]
            if slot < 22 and kind is not None and quantity > 0 and (stats[15] or label == tactical_labels[kind]):
                tactical_items.setdefault(kind, slot)
                tactical_counts[kind] = tactical_counts.get(kind, 0) + quantity
            if not stats[15] and first_unknown is None:
                first_unknown = (slot, tval)
            if tval in (21, 22, 23, 30, 31, 32, 33, 34, 35, 36, 40, 45):
                # The policy only uses bonuses the player has identified.
                gear[slot] = {
                    "id": stats[0], "type": tval, "name": name, "known": bool(stats[15]),
                    "weight": stats[8], "dice": tuple(stats[13:15]), "ac": stats[11],
                    "hit_bonus": stats[9] if stats[15] else 0,
                    "damage_bonus": stats[10] if stats[15] else 0,
                    "ac_bonus": stats[12] if stats[15] else 0,
                    "flags": stats[4] if stats[15] else 0,
                    "cursed": bool(stats[16] or stats[4] & 0x80000000) if stats[15] else False,
                }
        info.update({
            "ok": True,
            "version": fields.get("umoria-save"),
            "turn": int(fields["turn"]),
            "depth": int(fields["dun_level"]),
            "world_gen": int(fields["world_gen"]),
            "render_mode": int(fields["render_mode"]),
            "control_scheme": int(fields["control_scheme"]),
            "dead": int(fields.get("dead", "0")),
            "winner": int(fields.get("winner", "0")),
            "name": _sv_unescape(fields.get("name", "")),
            "gold": int(fields["gold"]),
            "level": int(fields["level"]),
            "exp": exp[0],
            "max_exp": exp[1] if len(exp) > 1 else None,
            "hp": hp[0],
            "max_hp": hp[1],
            "mana": mana[0],
            "max_mana": mana[1],
            "max_depth": int(fields.get("max_depth", "0")),
            "pos": fields.get("pos", ""),
            "items": len(items),
            "pack_slots_used": pack_slots_used,
            "disposable_pack_slots": disposable_pack_slots,
            "light_fuel": light_fuel,
            "packed_light_fuel": packed_light,
            "food_remaining": timers[3],
            "safe_food_in_pack": safe_food,
            "safe_food_slots": safe_food_slots,
            "packed_nutrition": packed_nutrition,
            "travel_food_in_pack": travel_food,
            "recall_countdown": timers[18],
            "detect_invisible_countdown": timers[17],
            # Keep these offsets in sync with sv_timers in core/save.blood.
            "afraid_countdown": timers[7],
            "heroism_countdown": max(timers[12], timers[13]),
            "poison_countdown": timers[8],
            "confusion_countdown": timers[2],
            "bless_countdown": timers[14],
            "heat_resistance_countdown": timers[15],
            "tactical_items": tactical_items,
            "tactical_counts": tactical_counts,
            "gear": gear,
            "first_unidentified_item": first_unknown,
            "strength_and_dexterity": (ints("stats")[0], ints("stats")[3]),
            "stocks": stock_count,
            "spells": len(spell_order),
            "prayers": {
                "class": int(fields["class"]), "books": prayer_books, "learned": spell_state[0],
                "worked": spell_state[1], "forgotten": spell_state[2], "can_learn": spell_state[3],
                "order": tuple(int(spell) for spell in spell_order),
            },
        })
    except (KeyError, ValueError) as exc:
        info["ok"] = False
        info["error"] = f"ugyldig gemmefil: {exc}"
    return info


def compare_hud_to_save(hud, save):
    """Compare parsed HUD fields against a parsed save. Returns (ok, mismatches)."""
    checks = [
        ("HP", hud.get("hp"), save.get("hp")),
        ("max HP", hud.get("max_hp"), save.get("max_hp")),
        ("mana", hud.get("mana"), save.get("mana")),
        ("max mana", hud.get("max_mana"), save.get("max_mana")),
        ("dybde", hud.get("depth"), save.get("depth")),
        ("guld", hud.get("gold"), save.get("gold")),
        ("XP", hud.get("exp"), save.get("exp")),
        ("level", hud.get("level"), save.get("level")),
    ]
    mismatches = []
    for label, a, b in checks:
        if a is None or b is None or a != b:
            mismatches.append(f"{label}: skærm={a} gemt={b}")
    hud_name = hud.get("name", "")
    save_name = save.get("name", "")
    if not hud_name or not save_name.startswith(hud_name[: max(1, len(hud_name))]):
        if hud_name != save_name:
            mismatches.append(f"navn: skærm={hud_name!r} gemt={save_name!r}")
    return len(mismatches) == 0, mismatches


# ----------------------------------------------------------------------- TUI logic

def bfs_map(cells, start, avoid_traps=False):
    from collections import deque
    dist = {start: 0}
    steps = {}
    q = deque([start])
    while q:
        r, c = q.popleft()
        base = dist[(r, c)]
        for dr, dc, _ in DIRS_8:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < MAP_ROWS and 0 <= nc < MAP_COLS):
                continue
            if (nr, nc) in dist:
                continue
            cell = cells[nr][nc]
            if cell in ("wall", "unknown") or (avoid_traps and cell == "trap"):
                continue
            dist[(nr, nc)] = base + 1
            steps[(nr, nc)] = steps.get((r, c), (nr, nc))
            q.append((nr, nc))
    return dist, steps


def choose_action(parsed, rng, mem, *, avoid_traps=False, allow_pickup=True):
    """Return (kind, payload, meta). kind is 'key', 'screen' or 'error'."""
    if parsed["kind"] != "playing":
        return ("screen", parsed["kind"], {})
    if parsed["player"] is None:
        return ("error", "no_player", {})
    grid = parsed["map"]
    pr, pc = parsed["player"]

    cells = [[classify_cell(ch, fg) for ch, fg in row] for row in grid]

    def cls(r, c):
        return cells[r][c]

    msg = parsed["message"]
    # Standing on an item the game announced on arrival: pick it up.
    if allow_pickup and re.match(r"^You see .+ here\.$", msg):
        return ("key", "g", {"reason": "pickup"})

    # Attack any adjacent monster.
    for dr, dc, key in DIRS_8:
        r, c = pr + dr, pc + dc
        if 0 <= r < MAP_ROWS and 0 <= c < MAP_COLS and cls(r, c) == "monster":
            return ("key", key, {"reason": "attack", "target": (r, c)})

    dist, steps = bfs_map(cells, (pr, pc), avoid_traps)

    # The camera scrolls, so use the visible terrain as well as the player cell
    # to distinguish revisiting a spot from moving in the centre of the screen.
    view = tuple(tuple("floor" if cell == "monster" else cell for cell in row) for row in cells)
    visits = mem.setdefault(view, {})
    routes = []
    for (r, c), d in dist.items():
        if d <= 0:
            continue
        cl = cls(r, c)
        step = steps[(r, c)]
        key = KEY_FOR_DELTA[(step[0] - pr, step[1] - pc)]
        if cl == "down_stair":
            priority, reason = 0, "stairs"
        elif cl == "item" and allow_pickup:
            priority, reason = 1, "item"
        else:
            frontier = cl == "door" or any(
                0 <= r + dr < MAP_ROWS and 0 <= c + dc < MAP_COLS
                and cls(r + dr, c + dc) == "unknown"
                for dr, dc, _ in DIRS_8
            )
            priority, reason = (2 if frontier else 3), "explore"
        routes.append(((visits.get(key, 0), priority, d), key, reason, cls(*step) == "down_stair"))

    if routes:
        best = min(route[0] for route in routes)
        _, key, reason, step_on_stairs = rng.choice([route for route in routes if route[0] == best])
    else:
        # A map with no known exit can still have an unlit adjacent tile.
        keys = [key for dr, dc, key in DIRS_8
                if 0 <= pr + dr < MAP_ROWS and 0 <= pc + dc < MAP_COLS
                and cls(pr + dr, pc + dc) not in ("wall", "trap")]
        if not keys:
            keys = [key for _, _, key in DIRS_8]
        best = min(visits.get(key, 0) for key in keys)
        key = rng.choice([key for key in keys if visits.get(key, 0) == best])
        reason, step_on_stairs = "stuck", False
    visits[key] = visits.get(key, 0) + 1
    return ("key", key, {"reason": reason, "step_on_stairs": step_on_stairs})


def do_save(sess, save_path, expected_gen=None):
    """Press S, verify the save message and parse + validate the save file."""
    before_frames = sess.screen.frames
    redraw = sess.send("S", timeout=1.5)
    parsed_after = parse_screen(sess.screen)
    details = []
    ok = True
    if not redraw:
        ok = False
        details.append("ingen skærmopdatering efter S")
    msg = parsed_after["message"]
    if "Game saved." not in msg:
        ok = False
        details.append(f"forventede 'Game saved.', fik {msg!r}")
    save = parse_save_file(save_path)
    if not save.get("exists"):
        ok = False
        details.append("gemmefil blev ikke oprettet")
    elif not save.get("ok"):
        ok = False
        details.append(save.get("error") or "ugyldig gemmefil")
    else:
        # HUD on screen should equal what was written to disk.
        hud_ok, mismatches = compare_hud_to_save(parsed_after, save)
        if not hud_ok:
            ok = False
            details.extend(mismatches)
        if save.get("render_mode") != 0:
            ok = False
            details.append(f"render_mode i gemmefil er {save.get('render_mode')}, ventede 0 (ASCII/TUI)")
        if expected_gen is not None:
            want = 0 if expected_gen == "classic" else 1
            if save.get("world_gen") != want:
                ok = False
                details.append(f"world_gen i gemmefil er {save.get('world_gen')}, ventede {want} ({expected_gen})")
    return ok, save, parsed_after, details


def quit_from_playing_and_verify(sess):
    """Press Q, expect 'Really quit? (y/n)', press y, verify exit code 0."""
    details = []
    ok = True
    redraw = sess.send("Q", timeout=1.5)
    parsed = parse_screen(sess.screen)
    if not redraw:
        ok = False
        details.append("ingen skærmopdatering efter Q")
    if parsed["kind"] != "quit_confirm" and "Really quit" not in parsed["message"]:
        ok = False
        details.append(f"forventede bekræftelse 'Really quit? (y/n)', fik {parsed['message']!r} (skærm={parsed['kind']})")
    else:
        if "Really quit" not in parsed["message"]:
            ok = False
            details.append(f"bekræftelseslinjen mangler 'Really quit': {parsed['message']!r}")
    try:
        os.write(sess.master, b"y")
    except OSError:
        pass
    code = sess.wait_exit(timeout=3.0)
    if code != 0:
        ok = False
        details.append(f"exit-kode efter Q/y var {code!r}, ventede 0")
    if not sess.leave_screen_seen():
        ok = False
        details.append("slut-sekvens for alternativ skærm (ESC[?1049l) mangler")
    return ok, code, details


def exit_from_end_screen(sess):
    """Quit from Death/Victory/Title: Q exits immediately without confirmation."""
    try:
        os.write(sess.master, b"Q")
    except OSError:
        pass
    code = sess.wait_exit(timeout=3.0)
    if code is None:
        sess.close()
    ok = code == 0
    details = [] if ok else [f"exit-kode fra slutskærm var {code!r}, ventede 0"]
    if ok and not sess.leave_screen_seen():
        ok = False
        details.append("slut-sekvens for alternativ skærm (ESC[?1049l) mangler")
    return ok, code, details


def check_overlay(sess, key, expect_kind, patterns, label):
    """Open an overlay, verify it rendered, close it with ESC and verify we are back."""
    details = []
    ok = True
    redraw = sess.send(key, timeout=1.5)
    parsed = parse_screen(sess.screen)
    if not redraw:
        ok = False
        details.append(f"{label}: ingen skærmopdatering")
    if parsed["kind"] != expect_kind:
        ok = False
        details.append(f"{label}: skærmtype {parsed['kind']!r}, ventede {expect_kind!r}")
    for pat in patterns:
        if not re.search(pat, parsed["raw_text"]):
            ok = False
            details.append(f"{label}: mangler mønster {pat!r}")
    closed = sess.send("\x1b", timeout=1.5)
    parsed2 = parse_screen(sess.screen)
    if not closed:
        ok = False
        details.append(f"{label}: ingen skærmopdatering efter ESC")
    if parsed2["kind"] != "playing" or parsed2["player"] is None:
        ok = False
        details.append(f"{label}: kom ikke tilbage til spillet efter ESC (skærm={parsed2['kind']!r})")
    return ok, details


def run_tui_playtest(binary, root, seed, gen, target_turns=120, rng_seed=0):
    rng = random.Random((seed * 1000003) ^ (0 if gen == "classic" else 0x5EED) ^ rng_seed)
    anomalies = []
    notes = []

    def add_anomaly(tag, msg):
        entry = f"[{tag}] {msg}"
        if entry not in anomalies:
            anomalies.append(entry)

    res = {
        "suite": "tui",
        "seed": seed,
        "gen": gen,
        "target_turns": target_turns,
        "actions": 0,
        "game_turns": None,
        "mid_game_turn": None,
        "start_hp": None,
        "start_max_hp": None,
        "end_hp": None,
        "end_max_hp": None,
        "min_hp": None,
        "level": None,
        "exp": 0,
        "gold": 0,
        "start_depth": 1,
        "max_depth": 1,
        "end_depth": None,
        "descended": 0,
        "save_ok": None,
        "save_message": None,
        "reload_ok": None,
        "reload_details": [],
        "final_save_ok": None,
        "inventory_ok": None,
        "screens_tested": [],
        "exit_clean": None,
        "exit_code": None,
        "exit_mode": None,
        "status": "OK",
        "killed_by": None,
        "anomalies": anomalies,
        "notes": notes,
    }

    try:
        os.remove(TUI_SAVE_PATH)
    except FileNotFoundError:
        pass
    except OSError as exc:
        notes.append(f"kunne ikke fjerne gammel gemmefil: {exc}")

    sess = None
    mem = {}
    last_good = None
    observed_depth = None
    allow_depth_change = False
    ended = False
    mid_action = max(10, target_turns // 2)
    reloaded = False
    ui_done = {"inventory": False, "help": False, "messages": False, "sheet": False}
    inventory_after_reload_done = False
    hang_reported = False

    def update_stats(parsed):
        nonlocal last_good
        if parsed["kind"] == "death":
            if parsed.get("death_level"):
                res["level"] = int(parsed["death_level"])
            if parsed.get("death_exp"):
                res["exp"] = int(parsed["death_exp"])
            if parsed.get("death_gold"):
                res["gold"] = int(parsed["death_gold"])
            if parsed.get("death_depth_text"):
                m = re.search(r"(\d+)\s*ft", parsed["death_depth_text"])
                if m:
                    d = int(m.group(1)) // 50
                    res["end_depth"] = d
                    res["max_depth"] = max(res["max_depth"], d)
            res["killed_by"] = parsed.get("killed_by")
            return
        if parsed["kind"] in ("playing", "victory"):
            if parsed["hp"] is not None:
                if res["min_hp"] is None or parsed["hp"] < res["min_hp"]:
                    res["min_hp"] = parsed["hp"]
                if res["start_hp"] is None:
                    res["start_hp"] = parsed["hp"]
                    res["start_max_hp"] = parsed["max_hp"]
                res["end_hp"] = parsed["hp"]
                res["end_max_hp"] = parsed["max_hp"]
            if parsed["level"] is not None:
                res["level"] = parsed["level"]
            if parsed["exp"] is not None and parsed["exp"] > res["exp"]:
                res["exp"] = parsed["exp"]
            if parsed["gold"] is not None and parsed["gold"] > res["gold"]:
                res["gold"] = parsed["gold"]
            if parsed["depth"] is not None:
                res["end_depth"] = parsed["depth"]
                res["max_depth"] = max(res["max_depth"], parsed["depth"])
            last_good = parsed

    def close_and_note(sess_obj):
        nonlocal sess
        if sess_obj is not None:
            sess_obj.close()
        sess = None

    try:
        args = [
            "--mode", "tui", "--controls", "vi", "--depth", "1", "--seed", str(seed),
            "--gen", gen, "--save", TUI_SAVE_PATH,
        ]
        sess = TuiSession(binary, args, root, timeout=6.0)
        parsed = parse_screen(sess.screen)
        if parsed["kind"] != "playing":
            add_anomaly("start", f"startskærm er {parsed['kind']!r}, ventede 'playing' (dybde 1)")
        update_stats(parsed)

        while not ended and res["actions"] < target_turns:
            if sess.exit_status is not None:
                add_anomaly("crash", f"processen afsluttede uventet med kode {sess.exit_status!r} efter {res['actions']} handlinger")
                ended = True
                break
            parsed = parse_screen(sess.screen)
            kind = parsed["kind"]
            update_stats(parsed)

            if kind == "death":
                res["status"] = "DØD"
                notes.append(f"spilleren døde efter {res['actions']} handlinger" + (f" (dræbt af {res['killed_by']})" if res["killed_by"] else ""))
                ok, code, det = exit_from_end_screen(sess)
                res["exit_clean"] = ok
                res["exit_code"] = code
                res["exit_mode"] = "dødsskærm"
                for d in det:
                    add_anomaly("afslutning", d)
                ended = True
                break
            if kind == "victory":
                notes.append(f"spilleren vandt spillet efter {res['actions']} handlinger")
                ok, code, det = exit_from_end_screen(sess)
                res["exit_clean"] = ok
                res["exit_code"] = code
                res["exit_mode"] = "sejrsskærm"
                for d in det:
                    add_anomaly("afslutning", d)
                ended = True
                break
            if kind in ("title", "quit_confirm", "dir_prompt", "item_prompt", "inventory",
                        "equipment", "help", "messages", "sheet", "spell_list", "options", "recall"):
                # An unexpected overlay: try to escape back to playing.
                add_anomaly("skærm", f"uventet skærm {kind!r} under spil (besked={parsed['message']!r})")
                if kind == "quit_confirm":
                    try:
                        os.write(sess.master, b"n")
                    except OSError:
                        pass
                    sess.pump_until(lambda: False, timeout=0.05, idle=0.01)
                else:
                    sess.send("\x1b", timeout=1.0)
                redraw = True
                parsed = parse_screen(sess.screen)
                if parsed["kind"] != "playing":
                    ended = True
                    break

            # Invariants while playing.
            if parsed["hp"] is not None and parsed["max_hp"] is not None:
                if parsed["hp"] < 0 or parsed["hp"] > parsed["max_hp"]:
                    add_anomaly("hp", f"HP {parsed['hp']}/{parsed['max_hp']} uden for 0..max")
                if parsed["hp"] <= 0 and parsed["kind"] == "playing":
                    add_anomaly("hp", f"HP={parsed['hp']} men skærmen er stadig 'playing'")
            if parsed["at_count"] != 1:
                add_anomaly("kort", f"fandt {parsed['at_count']} '@' på kortet (ventede 1)")
            if parsed["depth"] is not None and observed_depth is not None and parsed["depth"] != observed_depth:
                if not allow_depth_change:
                    add_anomaly("dybde", f"dybden ændrede sig uventet fra {observed_depth} til {parsed['depth']}")
                observed_depth = parsed["depth"]
            allow_depth_change = False
            if parsed["depth"] is not None:
                observed_depth = parsed["depth"]

            # Scheduled UI overlay checks (only while alive and playing).
            if not ui_done["inventory"] and res["actions"] >= 6:
                ok, det = check_overlay(sess, "i", "inventory",
                                        [r"Inventory \(\d+/22\)", r"\[ESC to close\]"], "lager")
                res["inventory_ok"] = ok
                ui_done["inventory"] = True
                res["screens_tested"].append("lager(i/Esc)")
                for d in det:
                    add_anomaly("lager", d)
                continue
            if not ui_done["help"] and res["actions"] >= 10:
                ok, det = check_overlay(sess, "?", "help", [r"Commands", r"\[ESC to close\]"], "hjælp")
                ui_done["help"] = True
                res["screens_tested"].append("hjælp(?/Esc)")
                for d in det:
                    add_anomaly("hjælp", d)
                continue
            if not ui_done["messages"] and res["actions"] >= 14:
                ok, det = check_overlay(sess, "\x10", "messages",
                                        [r"Message history", r"\[ESC to close\]"], "beskeder")
                ui_done["messages"] = True
                res["screens_tested"].append("beskeder(Ctrl+P/Esc)")
                for d in det:
                    add_anomaly("beskeder", d)
                continue
            if not ui_done["sheet"] and res["actions"] >= 18:
                ok, det = check_overlay(sess, "C", "sheet", [r"Name\s*:", r"\[ESC to close\]"], "karakterark")
                ui_done["sheet"] = True
                res["screens_tested"].append("karakterark(C/Esc)")
                for d in det:
                    add_anomaly("karakterark", d)
                continue

            # Mid-game save, clean quit, and reload.
            if not reloaded and res["actions"] >= mid_action:
                ok, save, parsed_after, det = do_save(sess, TUI_SAVE_PATH, expected_gen=gen)
                res["save_ok"] = ok
                res["save_message"] = parsed_after["message"]
                for d in det:
                    add_anomaly("gem", d)
                if save.get("ok"):
                    res["mid_game_turn"] = save.get("turn")
                    res["game_turns"] = save.get("turn")
                    # Fill final HUD values from the saved state too.
                    if res["end_hp"] is None:
                        res["end_hp"] = save.get("hp")
                        res["end_max_hp"] = save.get("max_hp")
                    res["end_depth"] = save.get("depth")
                    res["max_depth"] = max(res["max_depth"], save.get("depth") or 0)
                quit_ok, code, det2 = quit_from_playing_and_verify(sess)
                for d in det2:
                    add_anomaly("afslutning", d)
                if not quit_ok:
                    res["exit_clean"] = False
                    res["exit_code"] = code
                old_sess = sess
                sess = None
                old_sess.close()
                if not save.get("ok"):
                    # Without a valid save there is nothing to reload.
                    res["reload_ok"] = False
                    notes.append("kunne ikke genindlæse: gemmefilen var ugyldig")
                    ended = True
                    break
                if code != 0:
                    notes.append("hopper over genindlæsning fordi afslutningen fejlede")
                    res["reload_ok"] = False
                    ended = True
                    break
                save_hash_before = save.get("hash")
                sess = TuiSession(binary, [
                    "--mode", "tui", "--controls", "vi", "--load", TUI_SAVE_PATH, "--save", TUI_SAVE_PATH,
                ], root, timeout=6.0)
                parsed_reload = parse_screen(sess.screen)
                reload_details = []
                reload_ok = True
                if parsed_reload["kind"] != "playing":
                    reload_ok = False
                    reload_details.append(f"skærm efter genindlæsning er {parsed_reload['kind']!r}, ventede 'playing'")
                if parsed_reload["player"] is None:
                    reload_ok = False
                    reload_details.append("ingen '@' på kortet efter genindlæsning")
                hud_ok, mismatches = compare_hud_to_save(parsed_reload, save)
                if not hud_ok:
                    reload_ok = False
                    reload_details.extend(mismatches)
                # Loading must not modify the save file.
                try:
                    now_hash = hashlib.sha256(Path(TUI_SAVE_PATH).read_bytes()).hexdigest()
                    if save_hash_before and now_hash != save_hash_before:
                        reload_ok = False
                        reload_details.append("gemmefilen blev ændret under --load")
                except OSError as exc:
                    reload_ok = False
                    reload_details.append(f"kunne ikke læse gemmefilen efter genindlæsning: {exc}")
                res["reload_ok"] = reload_ok
                res["reload_details"] = reload_details
                for d in reload_details:
                    add_anomaly("genindlæs", d)
                if not reload_ok:
                    ended = True
                    break
                reloaded = True
                mem.clear()
                res["screens_tested"].append("gem(S)+genindlæs(--load)")
                parsed = parse_screen(sess.screen)
                update_stats(parsed)
                continue

            # Post-reload inventory check.
            if reloaded and not inventory_after_reload_done and res["actions"] >= mid_action + 4:
                ok, det = check_overlay(sess, "i", "inventory",
                                        [r"Inventory \(\d+/22\)", r"\[ESC to close\]"], "lager efter genindlæsning")
                inventory_after_reload_done = True
                res["screens_tested"].append("lager efter genindlæsning")
                for d in det:
                    add_anomaly("lager", d)
                continue

            # Autonomous decision.
            decision = choose_action(parsed, rng, mem)
            if decision[0] == "error":
                add_anomaly("bot", f"kunne ikke beslutte handling: {decision[1]}")
                ended = True
                break
            if decision[0] != "key":
                add_anomaly("bot", f"uventet beslutning: {decision}")
                ended = True
                break
            _, key, meta = decision
            prev_depth = parsed["depth"]
            redraw = sess.send(key, timeout=1.5)
            if sess.exit_status is not None:
                add_anomaly("crash", f"processen afsluttede under spill (tast {key!r}) med kode {sess.exit_status!r}")
                ended = True
                break
            if not redraw:
                add_anomaly("hæng", f"intet skærmbillede inden for 1,5 s efter tast {key!r} (årsag={meta.get('reason')})")
                hang_reported = True
                break
            res["actions"] += 1

            # If we just stepped onto a down staircase, press '>' to use it.
            if meta.get("step_on_stairs"):
                ok2 = sess.send(">", timeout=1.5)
                parsed_after = parse_screen(sess.screen)
                if sess.exit_status is not None:
                    add_anomaly("crash", f"processen afsluttede ved trappe med kode {sess.exit_status!r}")
                    ended = True
                    break
                if not ok2:
                    add_anomaly("hæng", "intet skærmbillede inden for 1,5 s efter '>'")
                    break
                new_depth = parsed_after["depth"]
                if parsed_after["kind"] == "playing" and prev_depth is not None and new_depth is not None:
                    if new_depth == prev_depth + 1:
                        res["descended"] += 1
                        observed_depth = new_depth
                        allow_depth_change = False
                        mem.clear()
                        res["max_depth"] = max(res["max_depth"], new_depth)
                        res["end_depth"] = new_depth
                    elif new_depth != prev_depth:
                        add_anomaly("dybde", f"dybde ændrede sig fra {prev_depth} til {new_depth} ved brug af '>'")
                        observed_depth = new_depth
                    else:
                        if "maze of down staircases" in parsed_after["message"]:
                            add_anomaly("dybde", f"besked sagde trappe ned, men dybden blev {new_depth}")
                        # Otherwise we probably did not land on the stairs; harmless.
                update_stats(parsed_after)
                continue

        # End of turn loop.
        if not ended and sess.exit_status is None:
            parsed = parse_screen(sess.screen)
            update_stats(parsed)
            if parsed["kind"] == "playing":
                ok, save, parsed_after, det = do_save(sess, TUI_SAVE_PATH, expected_gen=gen)
                res["final_save_ok"] = ok
                for d in det:
                    add_anomaly("slutgem", d)
                if save.get("ok"):
                    res["game_turns"] = save.get("turn")
                    res["end_hp"] = save.get("hp")
                    res["end_max_hp"] = save.get("max_hp")
                    res["end_depth"] = save.get("depth")
                    res["max_depth"] = max(res["max_depth"], save.get("depth") or 0)
                    res["gold"] = save.get("gold")
                    res["exp"] = save.get("exp")
                    res["level"] = save.get("level")
                    if res["mid_game_turn"] is not None and save.get("turn", 0) < res["mid_game_turn"]:
                        add_anomaly("slutgem", f"spiltræk faldt fra {res['mid_game_turn']} til {save.get('turn')} efter genindlæsning")
                quit_ok, code, det2 = quit_from_playing_and_verify(sess)
                res["exit_clean"] = quit_ok
                res["exit_code"] = code
                res["exit_mode"] = "Q/y"
                for d in det2:
                    add_anomaly("afslutning", d)
                ended = True
            elif parsed["kind"] in ("death", "victory"):
                if parsed["kind"] == "death":
                    res["status"] = "DØD"
                ok, code, det = exit_from_end_screen(sess)
                res["exit_clean"] = ok
                res["exit_code"] = code
                res["exit_mode"] = "slutskærm"
                for d in det:
                    add_anomaly("afslutning", d)
                ended = True
            else:
                add_anomaly("slutning", f"afsluttede på uventet skærm {parsed['kind']!r}")
                ended = True

        # If we broke out on a hang, terminate the process.
        if sess is not None and sess.exit_status is None and hang_reported:
            sess.close()
            res["exit_clean"] = False

        # Check the raw terminal stream for host error messages.
        if sess is not None:
            raw_tail = bytes(sess.raw[-200000:])
            for needle, label in ((b"umoria-blood:", "fejlbesked fra programmet"), (b"panic", "panic i output")):
                if needle in raw_tail:
                    add_anomaly("output", f"{label}: fundet i terminaloutput")

    except Exception as exc:  # keep the report running if the bot itself fails
        add_anomaly("bot-exception", f"{type(exc).__name__}: {exc}")
    finally:
        if sess is not None:
            sess.close()

    if res["status"] != "DØD":
        if anomalies:
            res["status"] = "FEJL"
    if res["game_turns"] is None:
        res["game_turns"] = "?"
    if res["exit_clean"] is None:
        res["exit_clean"] = False
        if not anomalies:
            add_anomaly("afslutning", "afslutning blev ikke verificeret")
    if res["start_hp"] is not None:
        res["start_hp_text"] = f"{res['start_hp']}/{res['start_max_hp']}"
    if res["end_hp"] is not None:
        res["end_hp_text"] = f"{res['end_hp']}/{res['end_max_hp']}"
    res["anomalies"] = anomalies
    return res


# --------------------------------------------------------------------- PNG decoding

def validate_png(path, expect_w=960, expect_h=600):
    info = {
        "path": str(path), "ok": False, "errors": [],
        "width": None, "height": None, "size": None, "chunks": [],
        "distinct": 0, "variance": 0.0, "min": 0, "max": 0,
        "non_uniform": False, "hash": None, "black_ratio": 0.0,
    }
    errors = info["errors"]
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        errors.append(f"kunne ikke læse fil: {exc}")
        return info
    info["size"] = len(data)
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        errors.append("ugyldig PNG-signatur")
        return info
    pos = 8
    idat = bytearray()
    ihdr = None
    seen_iend = False
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        if pos + 12 + length > len(data):
            errors.append(f"afskåret chunk {tag!r}")
            break
        payload = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        info["chunks"].append(tag.decode("latin-1"))
        if (zlib.crc32(tag + payload) & 0xFFFFFFFF) != crc:
            errors.append(f"CRC-fejl i chunk {tag!r}")
        if tag == b"IHDR":
            if length != 13:
                errors.append("IHDR har forkert længde")
            else:
                ihdr = struct.unpack(">IIBBBBB", payload)
        elif tag == b"IDAT":
            idat.extend(payload)
        elif tag == b"IEND":
            seen_iend = True
        pos += 12 + length
    if ihdr is None:
        errors.append("mangler IHDR")
        return info
    w, h, depth, ctype, comp, filt, interlace = ihdr
    info["width"], info["height"] = w, h
    if (w, h) != (expect_w, expect_h):
        errors.append(f"dimensioner {w}x{h}, ventede {expect_w}x{expect_h}")
    if depth != 8 or ctype != 6:
        errors.append(f"IHDR er dybde={depth} farvetype={ctype}, ventede 8/6 (RGBA)")
    if comp != 0 or filt != 0 or interlace != 0:
        errors.append("uventet PNG-komprimering/filter/interlace")
    if not seen_iend:
        errors.append("mangler IEND-chunk")
    if not idat:
        errors.append("mangler IDAT-data")
        return info
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        errors.append(f"IDAT kunne ikke udpakkes: {exc}")
        return info
    stride = 1 + w * 4
    if len(raw) != h * stride:
        errors.append(f"udpakket størrelse {len(raw)}, ventede {h * stride}")
        return info
    for y in range(h):
        if raw[y * stride] != 0:
            errors.append(f"linje {y} har filter {raw[y * stride]} (ventede 0)")
            break

    # Sample a grid of pixels (~4k samples) for color/variance stats.
    step = max(1, int(((w * h) / 4000.0) ** 0.5))
    counts = {}
    n = 0
    s = [0, 0, 0]
    ss = [0, 0, 0]
    mins = [255, 255, 255]
    maxs = [0, 0, 0]
    black = 0
    alpha_bad = 0
    for y in range(0, h, step):
        line = raw[y * stride + 1:(y + 1) * stride]
        for x in range(0, w, step):
            off = x * 4
            r, g, b, a = line[off], line[off + 1], line[off + 2], line[off + 3]
            key = (r, g, b)
            counts[key] = counts.get(key, 0) + 1
            n += 1
            for i, v in enumerate((r, g, b)):
                s[i] += v
                ss[i] += v * v
                if v < mins[i]:
                    mins[i] = v
                if v > maxs[i]:
                    maxs[i] = v
            if r == 0 and g == 0 and b == 0:
                black += 1
            if a != 255:
                alpha_bad += 1
    if n == 0:
        errors.append("ingen prøver udtaget")
        return info
    variances = []
    for i in range(3):
        mean = s[i] / n
        variances.append(max(0.0, ss[i] / n - mean * mean))
    info["distinct"] = len(counts)
    info["variance"] = max(variances)
    info["min"] = min(mins)
    info["max"] = max(maxs)
    info["black_ratio"] = black / n
    info["hash"] = hashlib.sha256(raw).hexdigest()
    if alpha_bad:
        errors.append(f"{alpha_bad} prøver har alpha != 255")
    if len(counts) < 2 or info["variance"] < 1.0:
        errors.append(f"billedet er ensfarvet (farver={len(counts)}, varians={info['variance']:.2f})")
    if black / n > 0.999:
        errors.append("billedet er næsten helt sort")
    info["non_uniform"] = len(counts) >= 2 and info["variance"] >= 1.0
    info["ok"] = not errors
    return info


# ----------------------------------------------------------------------- smoke run

SMOKE_MODES = ["ascii", "2d", "3d"]
SMOKE_GENS = ["classic", "cavern"]
SMOKE_SEEDS = [42, 77]
SMOKE_DEPTHS = [0, 1, 2, 5, 50]


def run_smoke_suite(binary, root):
    anomalies = []
    notes = []
    if SMOKE_DIR.exists():
        shutil.rmtree(SMOKE_DIR, ignore_errors=True)
    SMOKE_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    hashes = {}
    for gen in SMOKE_GENS:
        for seed in SMOKE_SEEDS:
            for depth in SMOKE_DEPTHS:
                for mode in SMOKE_MODES:
                    png = SMOKE_DIR / f"{mode}_{gen}_d{depth}_s{seed}.png"
                    rel = png.name
                    entry = {
                        "suite": "smoke", "mode": mode, "gen": gen, "seed": seed,
                        "depth": depth, "file": rel, "path": str(png),
                        "cmd": [str(binary), "--mode", mode, "--gen", gen, "--seed", str(seed),
                                "--depth", str(depth), "--screenshot", str(png)],
                        "returncode": None, "stderr": "", "elapsed_ms": 0.0,
                        "png": None, "ok": False, "error": "",
                    }
                    t0 = time.monotonic()
                    try:
                        proc = subprocess.run(entry["cmd"], cwd=str(root), stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE, timeout=20)
                        entry["elapsed_ms"] = (time.monotonic() - t0) * 1000.0
                        entry["returncode"] = proc.returncode
                        entry["stderr"] = proc.stderr.decode("utf-8", "replace").strip()
                        stdout_text = proc.stdout.decode("utf-8", "replace").strip()
                        errs = []
                        if proc.returncode != 0:
                            errs.append(f"exit-kode {proc.returncode}")
                        if stdout_text != str(png):
                            errs.append(f"stdout var {stdout_text!r}, ventede stien til PNG")
                        if entry["stderr"]:
                            errs.append(f"stderr: {entry['stderr'][:200]}")
                        if not png.exists():
                            errs.append("PNG-filen blev ikke oprettet")
                        png_info = validate_png(png, 960, 600)
                        entry["png"] = png_info
                        errs.extend(png_info["errors"])
                        entry["ok"] = not errs
                        entry["error"] = "; ".join(errs)
                        if entry["ok"]:
                            hashes[(gen, seed, depth, mode)] = png_info["hash"]
                    except subprocess.TimeoutExpired:
                        entry["elapsed_ms"] = (time.monotonic() - t0) * 1000.0
                        entry["error"] = "timeout efter 20 s"
                    except Exception as exc:
                        entry["error"] = f"{type(exc).__name__}: {exc}"
                    if not entry["ok"]:
                        anomalies.append(
                            f"[smoke {mode}/{gen} frø {seed} dybde {depth}] {entry['error'] or 'fejl'}"
                        )
                    results.append(entry)

    # Cross-checks: the three views must render different frames, and the two
    # generators must differ on dungeon levels (depth > 0).
    for gen in SMOKE_GENS:
        for seed in SMOKE_SEEDS:
            for depth in SMOKE_DEPTHS:
                present = [m for m in SMOKE_MODES if (gen, seed, depth, m) in hashes]
                if len(present) == 3:
                    if len({hashes[(gen, seed, depth, m)] for m in present}) != 3:
                        anomalies.append(
                            f"[smoke {gen} frø {seed} dybde {depth}] identiske billeder mellem visningerne"
                        )
    for seed in SMOKE_SEEDS:
        for depth in SMOKE_DEPTHS:
            if depth == 0:
                continue
            for mode in SMOKE_MODES:
                a = hashes.get(("classic", seed, depth, mode))
                b = hashes.get(("cavern", seed, depth, mode))
                if a and b and a == b:
                    anomalies.append(
                        f"[smoke {mode} frø {seed} dybde {depth}] klassisk og cavern gav identisk billede"
                    )

    # Custom dimensions: verify --width/--height are honored exactly.
    size_checks = []
    for mode in SMOKE_MODES:
        png = SMOKE_DIR / f"size_{mode}_classic_d1_s42_320x200.png"
        entry = {
            "suite": "smoke-size", "mode": mode, "gen": "classic", "seed": 42, "depth": 1,
            "file": png.name, "path": str(png), "ok": False, "error": "", "png": None,
        }
        try:
            cmd = [str(binary), "--mode", mode, "--gen", "classic", "--seed", "42", "--depth", "1",
                   "--width", "320", "--height", "200", "--screenshot", str(png)]
            proc = subprocess.run(cmd, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
            errs = []
            if proc.returncode != 0:
                errs.append(f"exit-kode {proc.returncode}")
            info = validate_png(png, 320, 200)
            entry["png"] = info
            errs.extend(info["errors"])
            entry["ok"] = not errs
            entry["error"] = "; ".join(errs)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
        if not entry["ok"]:
            anomalies.append(f"[smoke størrelse {mode}] {entry['error']}")
        size_checks.append(entry)

    # Bloodshot export validation.
    export_cases = [
        ("classic", 42, 1, SMOKE_DIR / "bs"),
        ("cavern", 77, 10, SMOKE_DIR / "bs_cavern_d10_s77"),
        ("classic", 2026, 50, SMOKE_DIR / "bs_classic_d50_s2026"),
    ]
    export_results = []
    for gen, seed, depth, outdir in export_cases:
        entry = {
            "suite": "export", "gen": gen, "seed": seed, "depth": depth,
            "dir": str(outdir), "ok": False, "error": "",
            "returncode": None, "files": {}, "checks": {},
        }
        cmd = [str(binary), "--export-bloodshot", str(outdir), "--gen", gen,
               "--seed", str(seed), "--depth", str(depth)]
        try:
            proc = subprocess.run(cmd, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
            entry["returncode"] = proc.returncode
            errs = []
            if proc.returncode != 0:
                errs.append(f"exit-kode {proc.returncode}: {proc.stderr.decode('utf-8', 'replace')[:200]}")
            if proc.stderr:
                errs.append(f"stderr: {proc.stderr.decode('utf-8', 'replace')[:200]}")
            exp_errs, files_info, checks = validate_export(outdir, depth)
            entry["files"] = files_info
            entry["checks"] = checks
            errs.extend(exp_errs)
            entry["ok"] = not errs
            entry["error"] = "; ".join(errs)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
        if not entry["ok"]:
            anomalies.append(f"[eksport {gen} frø {seed} dybde {depth}] {entry['error']}")
        export_results.append(entry)

    return {
        "smoke": results,
        "size_checks": size_checks,
        "exports": export_results,
        "anomalies": anomalies,
        "notes": notes,
    }


def validate_export(outdir, expected_depth):
    outdir = Path(outdir)
    errors = []
    files = {}
    checks = {}
    expected_files = {
        "blood": outdir / "umoria_scene.blood",
        "obj": outdir / "umoria_dungeon.obj",
        "mtl": outdir / "umoria_dungeon.mtl",
    }
    for key, path in expected_files.items():
        try:
            data = path.read_text(encoding="utf-8")
            files[key] = {"path": str(path), "size": len(data.encode("utf-8")), "lines": len(data.splitlines())}
        except OSError as exc:
            errors.append(f"mangler/kan ikke læse {path.name}: {exc}")
            files[key] = {"path": str(path), "size": 0, "lines": 0}
            data = None
        if data is not None and len(data.strip()) == 0:
            errors.append(f"{path.name} er tom")

    # .blood scene
    path = expected_files["blood"]
    if path.exists():
        try:
            text = path.read_text(encoding="utf-8")
            ok = True
            for needle in ("namespace umoria_dungeon", "bloodshot", "pub fn main"):
                if needle not in text:
                    errors.append(f"umoria_scene.blood mangler {needle!r}")
                    ok = False
            if text.count("{") != text.count("}") or text.count("(") != text.count(")"):
                errors.append("umoria_scene.blood har ubalancerede parenteser/klammer")
                ok = False
            fn_count = text.count("fn ")
            if fn_count < 10:
                errors.append(f"umoria_scene.blood har kun {fn_count} funktioner")
                ok = False
            m = re.search(r"//\s*(\d+)\s*ft\s*\(L(\d+)\)", text)
            if not m:
                errors.append("umoria_scene.blood mangler dybde-kommentar")
                ok = False
            else:
                ft, lvl = int(m.group(1)), int(m.group(2))
                if lvl != expected_depth or ft != expected_depth * 50:
                    errors.append(f"scene-kommentar siger {ft} ft (L{lvl}), ventede {expected_depth * 50} ft (L{expected_depth})")
                    ok = False
            checks["blood"] = {"ok": ok, "functions": fn_count, "bytes": len(text.encode("utf-8"))}
        except OSError as exc:
            errors.append(f"kunne ikke læse umoria_scene.blood: {exc}")

    # .mtl materials
    mtl_names = []
    path = expected_files["mtl"]
    if path.exists():
        try:
            text = path.read_text(encoding="utf-8")
            mtl_names = re.findall(r"^newmtl\s+(\S+)", text, flags=re.M)
            kd_count = len(re.findall(r"^Kd\s+", text, flags=re.M))
            ok = len(mtl_names) > 0 and kd_count >= len(mtl_names)
            if not ok:
                errors.append(f"umoria_dungeon.mtl har {len(mtl_names)} materialer og {kd_count} Kd-linjer")
            checks["mtl"] = {"ok": ok, "materials": len(mtl_names), "kd": kd_count}
        except OSError as exc:
            errors.append(f"kunne ikke læse umoria_dungeon.mtl: {exc}")

    # .obj mesh + cross-references
    path = expected_files["obj"]
    if path.exists():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            v_count = vt_count = vn_count = f_count = 0
            usemtl = []
            bad_face = None
            first_line = lines[0] if lines else ""
            for line in lines:
                if line.startswith("v "):
                    v_count += 1
                elif line.startswith("vt "):
                    vt_count += 1
                elif line.startswith("vn "):
                    vn_count += 1
                elif line.startswith("usemtl "):
                    usemtl.append(line.split(None, 1)[1].strip())
                elif line.startswith("f "):
                    f_count += 1
                    for tok in line.split()[1:]:
                        parts = tok.split("/")
                        try:
                            vi = int(parts[0])
                            ti = int(parts[1]) if len(parts) > 1 and parts[1] else 1
                            ni = int(parts[2]) if len(parts) > 2 and parts[2] else 1
                        except ValueError:
                            bad_face = f"ugyldig face-reference {tok!r}"
                            break
                        if not (1 <= vi <= v_count + 100000):
                            pass
                    if bad_face:
                        break
            ok = True
            if not any("UMoria" in l for l in lines[:3]):
                errors.append("umoria_dungeon.obj mangler UMoria-header")
                ok = False
            if "mtllib umoria_dungeon.mtl" not in "\n".join(lines[:10]):
                errors.append("umoria_dungeon.obj mangler mtllib umoria_dungeon.mtl")
                ok = False
            if not any(l.startswith("o ") for l in lines):
                errors.append("umoria_dungeon.obj mangler objektdefinition")
                ok = False
            if v_count <= 0 or f_count <= 0 or vt_count <= 0 or vn_count <= 0:
                errors.append(f"umoria_dungeon.obj har ufuldstændig geometri (v={v_count}, vt={vt_count}, vn={vn_count}, f={f_count})")
                ok = False
            if bad_face:
                errors.append(f"umoria_dungeon.obj: {bad_face}")
                ok = False
            # Validate all face indices now that totals are known.
            if ok and not bad_face:
                for line in lines:
                    if not line.startswith("f "):
                        continue
                    for tok in line.split()[1:]:
                        parts = tok.split("/")
                        try:
                            vi = int(parts[0])
                            ti = int(parts[1]) if len(parts) > 1 and parts[1] else 1
                            ni = int(parts[2]) if len(parts) > 2 and parts[2] else 1
                        except ValueError:
                            errors.append(f"umoria_dungeon.obj: ugyldig face-reference {tok!r}")
                            ok = False
                            break
                        if not (1 <= vi <= v_count and 1 <= ti <= vt_count and 1 <= ni <= vn_count):
                            errors.append(
                                f"umoria_dungeon.obj: face-indeks uden for interval ({vi}/{ti}/{ni}) "
                                f"med v={v_count}, vt={vt_count}, vn={vn_count}"
                            )
                            ok = False
                            break
                    if not ok:
                        break
            if mtl_names:
                missing = sorted(set(usemtl) - set(mtl_names))
                if missing:
                    errors.append(f"umoria_dungeon.obj bruger materialer uden newmtl: {', '.join(missing)}")
                    ok = False
            else:
                errors.append("kunne ikke validere usemtl (mtl mangler)")
                ok = False
            checks["obj"] = {"ok": ok, "v": v_count, "vt": vt_count, "vn": vn_count, "f": f_count,
                             "usemtl": len(set(usemtl))}
        except OSError as exc:
            errors.append(f"kunne ikke læse umoria_dungeon.obj: {exc}")

    return errors, files, checks


# ------------------------------------------------------------------------ reporting

def status_word(ok):
    return "OK" if ok else "FEJL"


def build_report(tui_results, smoke_bundle, binary, elapsed, started_at):
    lines = []
    tui_anoms = []
    smoke_anoms = []
    for r in tui_results:
        tui_anoms.extend([f"[TUI frø {r['seed']} {r['gen']}] " + a if not a.startswith("[") else
                          f"[TUI frø {r['seed']} {r['gen']}] {a}" for a in r["anomalies"]])
    if smoke_bundle:
        smoke_anoms = smoke_bundle.get("anomalies", [])

    all_anoms = tui_anoms + smoke_anoms
    smoke_fail = 0
    smoke_total = 0
    export_fail = 0
    export_total = 0
    if smoke_bundle:
        smoke_total = len(smoke_bundle["smoke"]) + len(smoke_bundle.get("size_checks", []))
        smoke_fail = sum(1 for r in smoke_bundle["smoke"] if not r["ok"]) + \
            sum(1 for r in smoke_bundle.get("size_checks", []) if not r["ok"])
        export_total = len(smoke_bundle["exports"])
        export_fail = sum(1 for r in smoke_bundle["exports"] if not r["ok"])
    tui_deaths = sum(1 for r in tui_results if r["status"] == "DØD")
    tui_fail = sum(1 for r in tui_results if r["status"] == "FEJL")
    overall_ok = not all_anoms and tui_fail == 0 and smoke_fail == 0 and export_fail == 0

    lines.append("# Playtest-rapport – umoria-blood")
    lines.append("")
    lines.append(f"- Kørt: {started_at}")
    lines.append(f"- Varighed: {elapsed:.2f} s")
    lines.append(f"- Binær: `{binary}`")
    lines.append(f"- Samlet resultat: **{'BESTÅET' if overall_ok else 'FEJL FUNDET'}**")
    lines.append(f"- TUI-playtest: {len(tui_results)} kørsler ({tui_deaths} døde, {tui_fail} fejlede)")
    if smoke_bundle:
        lines.append(f"- Smoke-skærmbilleder: {smoke_total} kørsler, {smoke_total - smoke_fail} bestået, {smoke_fail} fejlet")
        lines.append(f"- Bloodshot-eksport: {export_total} kørsler, {export_total - export_fail} bestået, {export_fail} fejlet")
    lines.append(f"- Fundne fejl/anomaliar: {len(all_anoms)}")
    lines.append("")

    if tui_results:
        lines.append("## TUI-playtest (autonom spiller i PTY 80x24)")
        lines.append("")
        lines.append("| Frø | Generator | Handlinger | Spiltræk | HP start→slut | Min HP | Level | XP | Guld | Dybde start→max | Trapper ned | Skærme testet | Gem/indlæs | Afslutning | Status | Anmærkninger |")
        lines.append("|---:|---|---:|---:|---|---:|---:|---:|---:|---|---:|---|---|---|---|---|")
        for r in tui_results:
            screens = ", ".join(r.get("screens_tested", [])) or "-"
            if r.get("save_ok") is None:
                save_load = "-"
            else:
                sl_ok = bool(r.get("save_ok")) and bool(r.get("reload_ok"))
                if r.get("final_save_ok") is False:
                    sl_ok = False
                save_load = ("OK" if sl_ok else "FEJL")
                if r.get("mid_game_turn") is not None:
                    save_load += f" (træk {r['mid_game_turn']})"
            if r.get("exit_clean"):
                exit_txt = f"ren (kode {r.get('exit_code')})"
            else:
                exit_txt = f"FEJL (kode {r.get('exit_code')})"
            depth_txt = f"{r.get('start_depth')}→{r.get('max_depth')}"
            notes = []
            if r.get("killed_by"):
                notes.append(f"dræbt af {r['killed_by']}")
            for n in r.get("notes", []):
                if n not in notes:
                    notes.append(n)
            if r.get("reload_details"):
                notes.extend(r["reload_details"])
            for a in r.get("anomalies", []):
                notes.append(a)
            note_txt = "; ".join(notes) if notes else "-"
            note_txt = note_txt.replace("|", "/").replace("\n", " ")
            lines.append(
                f"| {r['seed']} | {r['gen']} | {r['actions']}/{r['target_turns']} | {r['game_turns']} | "
                f"{r.get('start_hp_text', '-')}→{r.get('end_hp_text', '-')} | {r.get('min_hp', '-') if r.get('min_hp') is not None else '-'} | "
                f"{r.get('level', '-') if r.get('level') is not None else '-'} | {r.get('exp', '-')} | {r.get('gold', '-')} | "
                f"{depth_txt} | {r.get('descended', 0)} | {screens} | {save_load} | {exit_txt} | {r['status']} | {note_txt} |"
            )
        lines.append("")
        lines.append("Forklaring: *Handlinger* = antal bot-taster mod målet; *Spiltræk* = spillets eget `turn`-tal fra gemmefilen; "
                     "*HP start→slut* = HP/maxHP; *Dybde* = startdybde→højeste dybde; *Trapper ned* = antal gange spilleren tog trappen ned.")
        lines.append("")

    if smoke_bundle:
        lines.append("## Smoke-tests (headless skærmbilleder)")
        lines.append("")
        lines.append("| Visning | Generator | Frø | Dybde | Billede | Dimensioner | Farver (prøver) | Varians | Status |")
        lines.append("|---|---|---:|---:|---|---|---:|---:|---|")
        for r in smoke_bundle["smoke"]:
            png = r.get("png") or {}
            dims = f"{png.get('width')}×{png.get('height')}" if png.get("width") else "-"
            colours = png.get("distinct", "-") if png else "-"
            var = f"{png.get('variance', 0.0):.1f}" if png else "-"
            status = "OK" if r["ok"] else "FEJL"
            note = r.get("error", "")
            if note:
                status += f": {note[:120]}"
            lines.append(f"| {r['mode']} | {r['gen']} | {r['seed']} | {r['depth']} | `{r['file']}` | {dims} | {colours} | {var} | {status} |")
        if smoke_bundle.get("size_checks"):
            lines.append("")
            lines.append("### Brugerdefinerede dimensioner (--width 320 --height 200)")
            lines.append("")
            lines.append("| Visning | Billede | Dimensioner | Farver | Varians | Status |")
            lines.append("|---|---|---|---:|---:|---|")
            for r in smoke_bundle["size_checks"]:
                png = r.get("png") or {}
                dims = f"{png.get('width')}×{png.get('height')}" if png.get("width") else "-"
                lines.append(
                    f"| {r['mode']} | `{r['file']}` | {dims} | {png.get('distinct', '-')} | "
                    f"{png.get('variance', 0.0):.1f} | {('OK' if r['ok'] else 'FEJL: ' + r.get('error', ''))} |"
                )
        lines.append("")
        lines.append("## Bloodshot-eksport")
        lines.append("")
        lines.append("| Generator | Frø | Dybde | Mappe | Filer (bytes) | .blood | .obj (v/f) | .mtl (mat.) | Status |")
        lines.append("|---|---:|---:|---|---|---|---|---|---|")
        for r in smoke_bundle["exports"]:
            files = r.get("files", {})
            fsize = ", ".join(f"{k}={v.get('size', 0)}" for k, v in files.items())
            checks = r.get("checks", {})
            blood_c = checks.get("blood", {})
            obj_c = checks.get("obj", {})
            mtl_c = checks.get("mtl", {})
            blood_txt = f"{blood_c.get('functions', '-')} fn" if blood_c.get("ok") else "FEJL"
            obj_txt = f"{obj_c.get('v', '-')}/{obj_c.get('f', '-')}" if obj_c.get("ok") else "FEJL"
            mtl_txt = f"{mtl_c.get('materials', '-')}" if mtl_c.get("ok") else "FEJL"
            status = "OK" if r["ok"] else f"FEJL: {r.get('error', '')[:160]}"
            lines.append(
                f"| {r['gen']} | {r['seed']} | {r['depth']} | `{r['dir']}` | {fsize} | {blood_txt} | {obj_txt} | {mtl_txt} | {status} |"
            )
        lines.append("")
        lines.append(f"Alle smoke-billeder ligger i `{SMOKE_DIR}`. PNG valideres for signatur, IHDR (960×600, 8-bit RGBA), "
                     "chunk-CRC'er, udpakket størrelse, filtertype 0 samt farve- og pixelsvarians (fangst af blanke/sorte skærme).")
        lines.append("")

    lines.append("## Fundne fejl og anomaliar")
    lines.append("")
    if all_anoms:
        for a in all_anoms:
            lines.append(f"- {a}")
    else:
        lines.append("Ingen fejl eller anomaliar fundet.")
    lines.append("")
    if tui_deaths:
        lines.append(f"Bemærk: {tui_deaths} TUI-kørsel(er) endte med spillerens død. Det er et gyldigt spillforløb og tælles ikke som fejl.")
        lines.append("")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------- command line

def parse_seed_list(text):
    seeds = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        seeds.append(int(part))
    return seeds


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Automatisk playtest- og soak-test-bot for umoria-blood (kun Python-standardbibliotek).",
    )
    parser.add_argument("--tui-playtest", action="store_true", help="kør autonom TUI-playtest i PTY")
    parser.add_argument("--smoke", action="store_true", help="kør headless smoke- og regressionssuite")
    parser.add_argument("--all", action="store_true", help="kør både TUI-playtest og smoke")
    parser.add_argument("--report", metavar="PATH", help="skriv Markdown-rapport til PATH")
    parser.add_argument("--turns", type=int, default=120, help="antal træk pr. TUI-kørsel (standard 120)")
    parser.add_argument("--tui-seeds", default="42,77,101,2026", help="kommaseparerede frø til TUI-playtest")
    parser.add_argument("--tui-gens", default="classic,cavern", help="kommaseparerede generatorer til TUI-playtest")
    parser.add_argument("--binary", default=str(DEFAULT_BINARY), help="sti til umoria-blood-binæren")
    args = parser.parse_args(argv)

    do_tui = args.tui_playtest or args.all
    do_smoke = args.smoke or args.all
    if not do_tui and not do_smoke:
        do_tui = True
        do_smoke = True

    binary = Path(args.binary).resolve()
    if not binary.exists():
        print(f"playtest_bot: binæren findes ikke: {binary}", file=sys.stderr)
        return 2

    root = binary.parent if (binary.parent / "assets").exists() else PROJECT_ROOT
    started_at = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    t0 = time.monotonic()

    tui_results = []
    if do_tui:
        seeds = parse_seed_list(args.tui_seeds)
        gens = [g.strip() for g in args.tui_gens.split(",") if g.strip()]
        for gen in gens:
            if gen not in ("classic", "cavern"):
                print(f"playtest_bot: ukendt generator {gen!r} (brug classic/cavern)", file=sys.stderr)
                return 2
        for seed in seeds:
            for gen in gens:
                res = run_tui_playtest(binary, root, seed, gen, target_turns=args.turns)
                tui_results.append(res)
                print(f"[TUI] frø {seed} {gen}: {res['status']} – {res['actions']} handlinger, "
                      f"spiltræk {res['game_turns']}, HP {res.get('start_hp_text', '-')}→{res.get('end_hp_text', '-')}, "
                      f"dybde {res['start_depth']}→{res['max_depth']}, "
                      f"gem/indlæs {'OK' if res.get('save_ok') and res.get('reload_ok') else 'FEJL'}, "
                      f"afslutning {'ren' if res.get('exit_clean') else 'FEJL'}",
                      file=sys.stderr)

    smoke_bundle = None
    if do_smoke:
        smoke_bundle = run_smoke_suite(binary, root)
        ok_smoke = sum(1 for r in smoke_bundle["smoke"] if r["ok"])
        ok_exp = sum(1 for r in smoke_bundle["exports"] if r["ok"])
        print(f"[SMOKE] {ok_smoke}/{len(smoke_bundle['smoke'])} skærmbilleder OK, "
              f"{ok_exp}/{len(smoke_bundle['exports'])} eksporter OK", file=sys.stderr)

    elapsed = time.monotonic() - t0
    report = build_report(tui_results, smoke_bundle, binary, elapsed, started_at)
    print(report)

    if args.report:
        report_path = Path(args.report)
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(report, encoding="utf-8")
        except OSError as exc:
            print(f"playtest_bot: kunne ikke skrive rapporten {report_path}: {exc}", file=sys.stderr)
            return 2

    # Exit non-zero when any anomaly was recorded.
    anomalies = []
    for r in tui_results:
        anomalies.extend(r["anomalies"])
    if smoke_bundle:
        anomalies.extend(smoke_bundle["anomalies"])
    failures = [r for r in tui_results if r["status"] == "FEJL"]
    return 1 if (anomalies or failures) else 0


if __name__ == "__main__":
    sys.exit(main())
