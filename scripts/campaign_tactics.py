"""React to combat messages when the terminal map cannot show an attacker."""

import re
from collections import Counter

from playtest_bot import DIRS_8, classify_cell


UNSEEN_ATTACK = re.compile(
    r"^It (?:hits|misses|bites|claws|stings|touches|kicks|crushes|tramples|attacks) you\."
    r"|^It (?:gazes at|breathes on|spits on|crawls on|drools on) you\."
)
UNSEEN_SWING = re.compile(r"^You (?:hit|miss) it\.")
UNSEEN_KILL = re.compile(r"^You have (?:slain|killed) it\.")
STAT_DRAIN_MESSAGES = {
    "You feel more clumsy.", "Your health is damaged!",
    "You have trouble thinking clearly.", "Your wisdom is drained.",
}


def visible_target(hud, min_distance=1, max_distance=18, *, glyph=None):
    """Choose the first visible enemy along an unobstructed direction."""
    row, col = hud["player"]
    grid = hud["map"]
    targets = []
    for dr, dc, key in DIRS_8:
        for distance in range(1, max_distance + 1):
            r, c = row + dr * distance, col + dc * distance
            if not (0 <= r < len(grid) and 0 <= c < len(grid[0])):
                break
            ch, fg = grid[r][c]
            category = classify_cell(ch, fg)
            if category in ("door", "wall", "unknown"):
                break
            if category == "monster":
                if distance >= min_distance and (glyph is None or ch == glyph):
                    targets.append((ch != "B", distance, key))
                break
    return min(targets) if targets else None


def retreat_step(
    hud, floor, exit_step=None, remembered_enemies=(), *, prefer_exit=False, priority_enemies=(), retreat_tiles=None,
):
    grid = hud["map"]
    row, col = hud["player"]
    enemies = [(r, c) for r, line in enumerate(grid) for c, (ch, fg) in enumerate(line)
               if classify_cell(ch, fg) == "monster"]
    y, x = floor.position
    previous_step = floor.trail[-2] if len(floor.trail) >= 2 else None
    enemies.extend((row + my - y, col + mx - x) for my, mx in remembered_enemies)
    options = []
    for dr, dc, key in DIRS_8:
        screen_pos = (row + dr, col + dc)
        r, c = screen_pos
        target = y + dr, x + dc
        if not (0 <= r < len(grid) and 0 <= c < len(grid[0])) or screen_pos in enemies:
            continue
        if (floor.terrain.get(target) not in ("floor", "item", "gold", "up_stair", "down_stair")
                or floor.blocked[floor.position, target]):
            continue
        distance = min((max(abs(r - er), abs(c - ec)) for er, ec in enemies), default=0)
        priority_distance = min((max(abs(r - er), abs(c - ec)) for er, ec in priority_enemies), default=0)
        exits = sum(floor.terrain.get((target[0] + dy, target[1] + dx)) in ("floor", "gold", "up_stair", "down_stair")
                    for dy, dx, _ in DIRS_8)
        safe_exit_step = target == exit_step and (not priority_enemies or priority_distance >= 2)
        repeat_cost = max(0, (retreat_tiles or {}).get(target, 0) - 1)
        rank = (
            prefer_exit and safe_exit_step, priority_distance, distance >= 2, -repeat_cost, distance,
            target == previous_step, target == exit_step, exits, -floor.visits[target],
        )
        options.append((rank, key, target))
    if options:
        _, key, target = max(options)
        return key, target
    return None


class UnseenCombat:
    def __init__(self):
        self.last_contact = -100
        self.last_move = None
        self.attempt = None
        self.engaged = None
        self.tried = Counter()

    def observe(self, pos, turn, message, terrain):
        kept_position = False
        walked = False
        if self.attempt is not None:
            source, target = self.attempt
            kept_position = pos == source and terrain.get(target) in ("floor", "item", "up_stair", "down_stair")
            walked = pos == target
            if kept_position and (UNSEEN_SWING.match(message) or UNSEEN_ATTACK.match(message)):
                self.engaged = source, target
            else:
                self.engaged = None
            self.attempt = None
        if UNSEEN_KILL.match(message):
            self.last_contact = -100
            self.engaged = None
            self.tried.clear()
        elif UNSEEN_ATTACK.match(message) or UNSEEN_SWING.match(message):
            self.note_contact(turn)
        if self.last_move is None or self.last_move[1] != pos:
            self.last_move = (self.last_move[1] if self.last_move else pos, pos)
        return walked

    def active(self, turn):
        return turn <= self.last_contact + 2

    def note_contact(self, turn):
        if not self.active(turn):
            self.tried.clear()
        self.last_contact = turn

    def choose(self, pos, terrain, dimensions):
        height, width = dimensions
        row, col = pos
        options = []
        for dr, dc, key in DIRS_8:
            target = row + dr, col + dc
            if not (0 <= target[0] < height and 0 <= target[1] < width):
                continue
            tile = terrain.get(target, "unknown")
            if tile in ("wall", "trap", "door"):
                continue
            edge = pos, target
            rank = (edge != self.engaged, self.tried[edge], tile == "unknown", target != self.last_move[0])
            options.append((rank, key, target))
        if options:
            _, key, target = min(options)
            self.attempt = pos, target
            self.tried[self.attempt] += 1
            return key
        return None
