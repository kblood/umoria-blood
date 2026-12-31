"""Remember terminal map observations in level coordinates during a campaign."""

from collections import Counter, deque
from heapq import heappop, heappush

from playtest_bot import DIRS_8, classify_cell


class FloorNavigation:
    def __init__(self):
        self.terrain = {}
        self.visits = Counter()
        self.blocked = Counter()
        self.resistant_doors = set()
        self.trap_attempts = Counter()
        self.drain_danger = Counter()
        self.poison_molds = set()
        self.avoid_poison_molds = False
        self.drain_cause = None
        self.stairs = set()
        self.food_tiles = set()
        self.search_attempts = Counter()
        self.position = None
        self.trail = deque(maxlen=12)
        self.attempt = None
        self.dimension = (66, 198)

    def observe(self, position, origin, grid, dimensions, *, confused=False, message=""):
        self.dimension = dimensions
        stepped = False
        if self.attempt:
            source, target = self.attempt
            if position == source and not confused:
                self.blocked[source, target] += 1
                if message in ("The door is locked. You failed to pick the lock.", "It appears to be stuck."):
                    self.resistant_doors.add(target)
            elif position == target:
                self.blocked.pop((source, target), None)
                stepped = True
            self.attempt = None
        if position != self.position:
            self.visits[position] += 1
            if self.position is not None and max(abs(position[0] - self.position[0]), abs(position[1] - self.position[1])) > 1:
                self.trail.clear()
            if len(self.trail) >= 2 and position == self.trail[-2]:
                self.trail.pop()
            else:
                self.trail.append(position)
        self.position = position
        top, left = origin
        for r, line in enumerate(grid):
            for c, (ch, fg) in enumerate(line):
                tile = (top + r, left + c)
                kind = classify_cell(ch, fg)
                if ch == "$" and kind == "item":
                    kind = "gold"
                if ch == "," and kind == "item":
                    self.food_tiles.add(tile)
                elif kind not in ("unknown", "player", "monster"):
                    self.food_tiles.discard(tile)
                if kind in ("monster", "player"):
                    self.terrain.setdefault(tile, "floor")
                elif kind != "unknown":
                    # Once a door opens, an attempted path through it is viable again.
                    if self.terrain.get(tile) == "door" and kind == "floor":
                        self.resistant_doors.discard(tile)
                        for dr, dc, _ in DIRS_8:
                            self.blocked.pop(((tile[0] + dr, tile[1] + dc), tile), None)
                    self.terrain[tile] = kind
                    if kind == "down_stair":
                        self.stairs.add(tile)
                    else:
                        self.stairs.discard(tile)
        return stepped

    def search_candidate(self, position, *, perimeter=False):
        attempt_limit = 10 if perimeter else 3
        if self.search_attempts[position] >= attempt_limit or self.terrain.get(position) != "floor":
            return False
        row, col = position
        walls = sum(
            self.terrain.get((row + dy, col + dx)) == "wall"
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))
        )
        return walls >= (1 if perimeter else 3)

    def route(self, rng, goal="down_stair", *, allow_traps=False, food_targets=()):
        """Find an exit or, when descending, a tile the bot has not visited."""
        start = self.position
        if goal != "gold" and self.terrain.get(start) == goal:
            return None, start
        if goal == "up_stair" and goal not in self.terrain.values():
            return None
        searching = goal in ("search", "search_perimeter")
        perimeter = goal == "search_perimeter"
        if searching and self.search_candidate(start, perimeter=perimeter):
            return None, start
        frontier = [(0, start)]
        costs = {start: 0}
        first = {}
        best_exploration = float("inf")
        exploration = []
        height, width = self.dimension
        while frontier:
            cost, pos = heappop(frontier)
            if cost != costs[pos]:
                continue
            if (goal == "explore" or (goal == "down_stair" and not self.stairs)) and cost > best_exploration:
                break
            kind = self.terrain.get(pos, "unknown")
            if pos != start:
                if (kind == goal or pos in food_targets
                        or searching and self.search_candidate(pos, perimeter=perimeter)):
                    return first[pos]
                if goal in ("down_stair", "explore") and not self.visits[pos]:
                    score = cost if kind in ("unknown", "item", "gold") else cost + 2
                    if score < best_exploration:
                        best_exploration = score
                        exploration.clear()
                    if score == best_exploration:
                        exploration.append(pos)
                if kind == "unknown":
                    continue
            row, col = pos
            for dr, dc, key in DIRS_8:
                target = (row + dr, col + dc)
                if not (0 <= target[0] < height and 0 <= target[1] < width):
                    continue
                tile = self.terrain.get(target, "unknown")
                if tile == "wall" or (tile == "trap" and not allow_traps):
                    continue
                fails = self.blocked[pos, target]
                if fails >= (12 if tile == "door" else 2):
                    continue
                score = cost + 1 + min(self.visits[target], 4) + fails * 5 + self.drain_danger[target]
                if self.poison_molds and any(
                    max(abs(target[0] - y), abs(target[1] - x)) <= 1 for y, x in self.poison_molds
                ):
                    if self.avoid_poison_molds:
                        continue
                    score += 40
                if tile == "trap":
                    score += 25
                if score < costs.get(target, float("inf")):
                    costs[target] = score
                    first[target] = first.get(pos, (key, target))
                    heappush(frontier, (score, target))
        if exploration:
            return first[rng.choice(exploration)]
        return None

    def mark_drain(self, position, cause):
        self.drain_cause = cause
        row, col = position
        # A nearby attacker can follow beyond the exact square of the hit.
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                target = row + dy, col + dx
                cost = 8 * (4 - max(abs(dy), abs(dx)))
                self.drain_danger[target] = max(self.drain_danger[target], cost)

    def should_bash(self, target):
        return (self.terrain.get(target) == "door" and self.blocked[self.position, target] > 0)

    def step_info(self, target):
        if self.terrain.get(target) == "down_stair":
            return "stairs", True
        if self.terrain.get(target) == "item":
            return "item", False
        if self.terrain.get(target) == "gold":
            return "seek_gold", False
        return "explore", False
