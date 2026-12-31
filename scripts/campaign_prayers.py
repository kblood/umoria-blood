"""Map learnt Priest and Paladin prayers to the TUI's book and line selections."""

# Index -> name, Priest and Paladin minimum level/mana.
PRAYERS = {
    0: ("Detect Evil", (1, 1), (1, 1)),
    1: ("Cure Light Wounds", (1, 2), (2, 2)),
    2: ("Bless", (1, 2), (3, 3)),
    3: ("Remove Fear", (1, 2), (5, 3)),
    4: ("Call Light", (3, 2), (5, 4)),
    5: ("Find Traps", (3, 3), (7, 5)),
    6: ("Detect Doors/Stairs", (3, 3), (7, 5)),
    7: ("Slow Poison", (3, 3), (9, 7)),
    9: ("Portal", (5, 4), (9, 8)),
    10: ("Cure Medium Wounds", (5, 4), (11, 9)),
    11: ("Chant", (5, 5), (11, 10)),
    13: ("Create Food", (7, 5), (13, 10)),
    15: ("Resist Heat and Cold", (7, 7), (15, 13)),
    16: ("Neutralize Poison", (9, 6), (15, 15)),
    17: ("Orb of Draining", (9, 7), (17, 15)),
    18: ("Cure Serious Wounds", (9, 7), (17, 15)),
    23: ("Cure Critical Wounds", (13, 11), (25, 20)),
    27: ("Heal", (21, 16), (33, 28)),
    28: ("Dispel Evil", (25, 20), (35, 32)),
}


def prayer_selection(state, prayer, level, mana):
    if state.get("class") not in (2, 5):
        return None
    _, priest, paladin = PRAYERS[prayer]
    min_level, cost = priest if state["class"] == 2 else paladin
    if level < min_level or mana < cost or state["forgotten"] & (1 << prayer):
        return None
    for book, pages in state["books"].items():
        known = pages & state["learned"]
        lines = [id for id in state["order"] if known & (1 << id)]
        if prayer in lines:
            return book, lines.index(prayer)
    return None
