"""Choose upgrades using identified items from the character's own save."""

from bisect import bisect_right


PACK_SLOTS = 22
WIELD_SLOT = 22
LIGHT_SLOT = 32
WEAPONS = {21, 22, 23}
ARMOR = {30, 31, 32, 33, 34, 35, 36}
GEAR_TYPES = WEAPONS | ARMOR | {40, 45}
ARMOR_SLOTS = {30: 30, 31: 27, 32: 31, 33: 23, 34: 26, 35: 25, 36: 25, 40: 24}
PROTECTION = {0x00000080: 3, 0x00080000: 5, 0x00100000: 3, 0x00200000: 3,
              0x00800000: 7, 0x01000000: 6, 0x02000000: 3}

# The game's base blows depend on strength relative to weight and on dexterity.
BLOWS = ((1, 1, 1, 1, 1, 1), (1, 1, 1, 1, 2, 2), (1, 1, 1, 2, 2, 3),
         (1, 1, 2, 2, 3, 3), (1, 2, 2, 3, 3, 4), (1, 2, 2, 3, 4, 4), (2, 2, 3, 3, 4, 4))


def worn_slot(item, gear):
    tval = item["type"]
    if tval in WEAPONS:
        return WIELD_SLOT
    if tval == 45:
        return 29 if 28 in gear and 29 not in gear else 28
    return ARMOR_SLOTS.get(tval)


def score(item, strength, dexterity):
    if item is None:
        return 0
    defense = item["ac"] + item["ac_bonus"] + sum(value for flag, value in PROTECTION.items() if item["flags"] & flag)
    if item["type"] not in WEAPONS:
        return defense + item["hit_bonus"] / 2
    weight = max(1, item["weight"])
    blows = 1
    if weight <= strength * 15:
        tier = bisect_right((2, 3, 4, 5, 7, 9), strength * 10 // weight)
        dex_tier = bisect_right((10, 19, 68, 108, 118), dexterity)
        blows = BLOWS[tier][dex_tier]
    count, sides = item["dice"]
    accuracy = max(0.25, 1 + (item["hit_bonus"] - max(0, weight - strength * 15)) / 20)
    slaying = 2 if item["flags"] & (0x00008000 | 0x00010000) else 0
    # The engine adds the Strength bonus to every landed blow.
    strength_damage = bisect_right((4, 5, 16, 17, 18, 94, 109, 117), strength) - 2
    damage_per_blow = max(0, count * (sides + 1) / 2 + strength_damage + item["damage_bonus"])
    return defense + blows * damage_per_blow * accuracy + slaying


def fingerprint(item):
    return (item["id"], item["flags"], item["hit_bonus"], item["damage_bonus"], item["ac_bonus"])


def upgrade(gear, attributes, rejected):
    options = []
    protected = sum(PROTECTION)
    for slot, item in gear.items():
        if slot >= PACK_SLOTS or not item["known"] or item["cursed"] or fingerprint(item) in rejected:
            continue
        target = worn_slot(item, gear)
        if target is None:
            continue
        worn = gear.get(target)
        if worn and (not worn["known"] or worn["cursed"] or worn["flags"] & protected & ~item["flags"]):
            continue
        gain = score(item, *attributes) - score(worn, *attributes)
        if gain >= 0.5:
            options.append((gain, -slot, target))
    if options:
        _, neg_slot, target = max(options)
        return -neg_slot, target
    return None


def sale_candidate(gear, attributes, merchant):
    accepted = {"2": ARMOR - {32}, "3": WEAPONS}.get(merchant, set())
    for slot, item in gear.items():
        if slot >= PACK_SLOTS or item["type"] not in accepted or not item["known"] or item["flags"] or item["cursed"]:
            continue
        worn = gear.get(worn_slot(item, gear))
        if worn and worn["known"] and not worn["cursed"] and score(worn, *attributes) > score(item, *attributes):
            return slot
    return None
