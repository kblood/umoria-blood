"""Rebuild game sheets, audit and Blood indices from checked-in masters."""

import re, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parents[1]
assets = ROOT / "assets"
src = assets / "source"
docs = ROOT / "docs"


def page(name, rows):
    im = Image.new("RGBA", (256, 64 * rows))
    im.paste(Image.open(src / f"atlas_{name}.png"))
    return im


def put(im, i, tile):
    im.paste(tile, (64 * (i % 4), 64 * (i // 4)))


def save(im, name):
    im.save(assets / f"atlas_{name}.png")
    (assets / f"atlas_{name}.rgba").write_bytes(im.tobytes())


def split(name, ys, xs):
    im = Image.open(src / (name + (".png" if name.startswith("atlas_") else ".webp"))).convert("RGBA")
    for y, b in zip(ys, ys[1:]):
        for x, r in zip(xs, xs[1:]):
            tile = im.crop((x, y, r, b))
            yield tile.crop(
                tile.getchannel("A").point(lambda a: 255 if a > 90 else 0).getbbox()
            )


def fit(tile, size=60):
    tile = tile.copy()
    tile.thumbnail((size, size), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (64, 64))
    out.paste(tile, ((64 - tile.width) // 2, 62 - tile.height))
    return out


old = "hero orc goblin skeleton kobold rat troll spider slime dragon ghost wizard merchant archmage demon chest".split()
folk = "urchin fool beggar pauper rogue drunk mercenary veteran mushrooms centipede icky mouse snake worms eye priest jelly frog ant harpy yeek louse naga traveler bat mold coins jackal fly gnome yeti shaman cobra rabbit tick zombie".split()
deep = "beetle ogre dragonfly giant flesh-golem dragon-bat golem hulk cube imp water scorpion fire mummy summoner stag-beetle wight berserker antlion vampire knight worm twin-troll ninja lich xorn twin-skeleton earth flea ogre-mage boots gloves cloak pick spear book".split()
base = dict(
    zip(old, split("atlas_entities", range(0, 257, 64), range(0, 257, 64)), strict=True)
)
base.update(
    zip(
        folk,
        split(
            "folk",
            [0, 217, 425, 634, 830, 1015, 1254],
            [0, 210, 420, 627, 835, 1046, 1254],
        ),
        strict=True,
    )
)
base.update(
    zip(
        deep,
        split("deep", [0, 209, 414, 626, 837, 1045, 1254], range(0, 1255, 209)),
        strict=True,
    )
)
ages = "hatchling adult elder rat wraith banshee wind earth bone-lizard bone-orc bone-troll skeleton rattler mamba wood knight-blue".split()
for j, xs in enumerate(
    [
        [0, 278, 604, 963, 1254],
        [0, 315, 599, 930, 1254],
        [0, 280, 588, 962, 1254],
        [0, 281, 584, 930, 1254],
    ]
):
    ys = [0, 300, 625, 938, 1254]
    base.update(
        zip(ages[j * 4 : j * 4 + 4], split("ages", ys[j : j + 2], xs), strict=True)
    )
items = page("items", 12)
for i, n in enumerate(deep[-6:]):
    put(items, 16 + i, fit(base[n]))
for i, t in enumerate(split("gear", [0, 312, 625, 922, 1254], range(0, 1255, 313))):
    put(items, 22 + i, fit(t))
for i, n in enumerate(["mushrooms", "mold"]):
    put(items, 38 + i, fit(base[n]))
put(items, 41, fit(base["chest"]))
flask = items.crop((64, 512, 128, 576))
oil = ImageOps.colorize(flask.convert("L"), "#32180a", "#ffe2a1", "#d07d25")
oil.putalpha(flask.getchannel("A"))
put(items, 40, oil)
save(items, "items")
# First match wins. Specific species precede their broader families.
rules = """skeleton 2 twin-skeleton
skeleton skeleton
mummified mummy
zombie zombie
ogre mage ogre-mage
two-headed twin-troll
dragon fly dragonfly
dragon bat dragon-bat
dragon dragon
ant lion antlion
centipede centipede
mushroom mushrooms
icky icky
mouse mouse
cobra cobra
snake|mamba snake
kobold kobold
worm mass worms
worm worm
eye$ eye
orc warrior orc
warrior mercenary
rogue|bandit|brigand rogue
priest priest
mage|magic user|necromancer|sorcerer wizard
jelly jelly
frog frog
 ant$ ant
harpy harpy
yeek yeek
louse louse
naga naga
hobbit traveler
bat$ bat
mold mold
coins coins
rat$ rat
jackal jackal
fly|gnat fly
gnome gnome
shaman shaman
orc orc
yeti yeti
tick tick
bunny rabbit
hobgoblin goblin
stag beetle stag-beetle
beetle beetle
ogre ogre
flea flea
flesh golem flesh-golem
golem golem
giant$ giant
hulk hulk
cube cube
quasit imp
troll troll
water water
fire fire
earth earth
scorpion scorpion
ooze slime
quylthulg summoner
wight wight
berzerker berserker
vampire vampire
knight knight
ninja ninja
lich lich
xorn xorn
spirit|ghost|wraith|poltergeist|soul|banshee|stalker ghost
human merchant
swordsman veteran
iggy archmage
balrog demon"""
colors = dict(
    white="ebf3ff",
    silver="aec7de",
    grey="92939a",
    yellow="ffcb16",
    black="635978",
    ebony="342c43",
    blue="388eff",
    brown="ae683b",
    green="63ce42",
    red="f43623",
    purple="bd53eb",
    violet="8850ed",
    copper="df773e",
    gold="ffbe17",
    clear="a6ebfc",
    crimson="ad1339",
    tan="e7bb78",
    ice="7ce8ff",
    frost="85cbff",
    lightning="69bafa",
    static="ffef79",
    glowing="befc4d",
    fire="ff6216",
    clay="df754d",
    iron="9497a4",
    cloud="ebecff",
    stone="999487",
    rot="89a338",
    rotting="96ae49",
    grape="a43bcd",
    bloodshot="ef4742",
    forest="3d995c",
    disenchanter="ce52fe",
    crystal="73ffff",
    nether="593687",
    spirit="76dcca",
    wooden="a5683f",
    copperhead="e78b54",
    radiation="a6fc30",
    death="715489",
    shimmering="f4aeff",
)


def recipe(i, name):
    n = name.lower()
    family = (
        folk[i]
        if i < 8
        else next(
            f
            for row in rules.splitlines()
            for pattern, f in [row.rsplit(" ", 1)]
            if re.search(pattern, n)
        )
    )
    tint = next((k for k in n.split() if k in colors), "")
    size = 60
    if family in "mouse fly louse flea tick gnome yeek kobold".split():
        size = 45
    if "young" in n or "novice" in n:
        size = 43
    if "mature" in n:
        size = 52
    if "metallic" in n:
        size = 49
    if i in (130, 133, 164, 181):
        size = 49
    if n.startswith(("master", "king", "emperor", "giant troll", "huge")):
        size = 64
    if family in ["skeleton", "mummy", "zombie"]:
        size = 43 if "kobold" in n else 54 if "orc" in n else 64 if "troll" in n else 58
        if "orc" in n:
            tint = "green"
        if "hobgoblin" in n:
            tint = "tan"
    if "multi-hued" in n or "iridescent" in n:
        tint = "rainbow"
    if family == "dragon":
        family = {"young": "hatchling", "mature": "adult", "ancient": "elder"}[
            n.split()[0]
        ]
    family = {
        63: "bone-lizard",
        92: "bone-orc",
        139: "bone-orc",
        221: "bone-troll",
        80: "rattler",
        118: "mamba",
        123: "wind",
        196: "banshee",
        200: "wood",
        188: "knight-blue",
        127: "knight-blue",
    }.get(i, family)
    if "wraith" in n:
        family = "wraith"
    if i in specials:
        tint = specials[i]
    return family, tint, size


specials = {
    127: "silver",
    114: "grey",
    19: "red",
    20: "tan",
    23: "blue",
    25: "blue",
    34: "violet",
    38: "tan",
    48: "green",
    60: "green",
    72: "rot",
    80: "tan",
    87: "white",
    95: "green",
    107: "grey",
    111: "yellow",
    112: "crimson",
    116: "red",
    120: "purple",
    123: "white",
    126: "grey",
    133: "tan",
    134: "silver",
    138: "brown",
    143: "gold",
    165: "crimson",
    170: "tan",
    177: "cloud",
    181: "brown",
    193: "green",
    195: "tan",
    196: "silver",
    205: "white",
    213: "red",
    224: "grey",
    225: "silver",
    230: "blue",
    232: "clear",
    233: "brown",
    235: "brown",
    240: "purple",
    246: "green",
    251: "tan",
    257: "gold",
    258: "silver",
    263: "gold",
    266: "blue",
    275: "gold",
}


def variant(f, tint, size):
    im = fit(base[f], size)
    # Remove disconnected fragments across old sheet boundaries.
    if f in old or f == "ant":
        alpha = im.getchannel("A")
        pixels = {
            (x, y) for x in range(64) for y in range(64) if alpha.getpixel((x, y)) > 48
        }
        while pixels:
            group = [pixels.pop()]
            for x, y in group:
                for pt in [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]:
                    if pt in pixels:
                        group.append(pt)
                        pixels.remove(pt)
            if len(group) < 35:
                for pt in group:
                    alpha.putpixel(pt, 0)
        im.putalpha(alpha.point(lambda v: 0 if v <= 48 else v))
    a = im.getchannel("A")
    if tint == "rainbow":
        hue = Image.linear_gradient("L").resize((64, 64))
        im = Image.merge(
            "HSV",
            (hue, Image.new("L", im.size, 210), im.convert("HSV").getchannel("V")),
        ).convert("RGB")
    elif tint:
        gray = ImageOps.autocontrast(im.convert("L"), mask=a)
        color = ImageOps.colorize(
            gray,
            "#100d19",
            "#fff4da",
            "#" + colors[tint],
            midpoint=113 if tint != "black" else 125,
        )
        im = Image.blend(color, im.convert("RGB"), 0.12)
    if tint == "clear":
        a = a.point(lambda p: int(p * 0.7))
    im.putalpha(a)
    if tint == "black" or ImageStat.Stat(im.convert("L"), a).mean[0] < 76:
        # Keep the rim above the board's alpha cutoff at solid edges.
        rim = Image.new("RGBA", im.size, "#a9bad1")
        rim.putalpha(a.filter(ImageFilter.MaxFilter(3)).point(lambda v: v * 0.69))
        im = Image.alpha_composite(rim, im)
    return im


def legacy(i, ch, magic, fp):
    if i >= 277:
        return i - 264
    if ch == "p":
        return 11 if (magic if fp else i in [24, 25, 121, 131, 213, 246, 266]) else 12
    if not fp and ch == "t":
        return 7 if i in [106, 146, 198, 204] else 12
    if not fp and ch == "j":
        return 5 if i == 58 else 8
    groups = (
        [
            "@",
            "o",
            "Hhqy",
            "sM",
            "kRn",
            "rbjZ",
            "TPOYUXg",
            "SacKtlFI",
            "",
            "dD",
            "GWEv",
            "LV",
            "",
            "",
            "B",
            "$",
        ]
        if fp
        else [
            "@",
            "o",
            "Hy",
            "sM",
            "knqR",
            "rbh",
            "TPUXYg",
            "SAKacFl",
            "JmOCQwief,",
            "Dd",
            "GW LzE",
            "V",
            "",
            "",
            "B",
            "$&",
        ]
    )
    return next((k for k, g in enumerate(groups) if ch in g), 8 if fp else 2)


rows = re.findall(
    r"""(\d+) => CreatureTemplate \{ id: \d+, name: "(.*?)".*?spells: (0x\w+),.*?sprite: '(.)'.*?level: (\d+)""",
    (ROOT / "core/data_creatures.blood").read_text(),
)
assert len(rows) == 279
entities = page("entities", 76)
indices = []
slots = {}
audit = []
for i, (idx, name, sp, ch, level) in enumerate(rows):
    assert i == int(idx)
    key = recipe(i, name)
    family, tint, size = key
    slot = 16 + i
    slots[key] = slot
    icon = variant(*key)
    if "Metallic" in name:
        icon = ImageEnhance.Contrast(icon).enhance(1.35)
    if any(word in name.lower() for word in ("speckled", "spotted", "mottled")):
        ink = ImageDraw.Draw(icon)
        for y in range(10, 58, 8):
            for x in range(5 + y % 3, 60, 9):
                if icon.getpixel((x, y))[3] > 245:
                    ink.ellipse((x - 1, y - 1, x + 1, y + 1), "#fff2bc")
    put(entities, slot, icon)
    indices.append(slot)
    a, b = [
        old[legacy(i, ch, int(sp, 16) != 0 and int(level) > 0, fp)]
        for fp in [False, True]
    ]
    kind = {
        "hatchling": "dragon",
        "adult": "dragon",
        "elder": "dragon",
        "bone-lizard": "skeleton",
        "bone-orc": "skeleton",
        "bone-troll": "skeleton",
        "twin-skeleton": "skeleton",
        "wraith": "ghost",
        "banshee": "ghost",
        "wind": "ghost",
        "shaman": "orc",
        "twin-troll": "troll",
        "jelly": "slime",
        "icky": "slime",
    }.get(family, family)
    status = (
        "wrong kind"
        if kind not in (a, b)
        else (
            "one wrong"
            if a != b
            else "variant" if family != kind or tint or size != 60 else "keep"
        )
    )
    audit.append(f"|{i}|{name}|{a}|{b}|{status}|{slot} · {tint} {family} {size}|")
assert len(slots) == len(rows)
print(len(slots), "recipes", max(indices))
save(entities, "entities")
# The procedural renderer and Bloodshot export still use sixteen coarse shapes.
categories = [
    "",
    "orc shaman",
    "goblin yeek gnome",
    "skeleton twin-skeleton mummy lich bone-lizard bone-orc bone-troll",
    "kobold naga imp",
    "rat mouse jackal rabbit bat snake cobra frog",
    "troll giant golem flesh-golem earth hulk xorn ogre twin-troll yeti",
    "ant centipede dragonfly flea fly tick louse scorpion beetle stag-beetle antlion",
    "slime icky mold jelly mushrooms cube worm worms eye summoner coins",
    "dragon dragon-bat hatchling adult elder",
    "ghost water fire wight banshee wind wraith",
    "wizard vampire priest ogre-mage",
    "",
    "archmage",
    "demon",
]
families = [
    next((j for j, g in enumerate(categories) if recipe(i, n)[0] in g.split()), 12)
    for i, (_, n, *_) in enumerate(rows)
]
(ROOT / "core/art_family.blood").write_text(
    """// Generated by scripts/build_art.py
namespace umoria_core

/// Coarse shape used by procedural graphics and the scene exporter.
pub fn art_family(id: u16) -> u8 {
    let families: [u8; 279] = [
"""
    + "".join(
        "        " + ", ".join(map(str, families[i : i + 16])) + ",\n"
        for i in range(0, len(rows), 16)
    )
    + """    ]
    if id >= 279 { return 12 }
    families[id.to_u64()]
}
"""
)
# Repeating earth, overlapping terracotta courses and timber shop fronts.
rng = random.Random(3107)
terrain = page("terrain", 8)


def grain(im, amount):
    for y in range(64):
        for x in range(64):
            d = rng.randint(-amount, amount)
            im.putpixel((x, y), tuple(c + d for c in im.getpixel((x, y))[:3]) + (255,))
    return im


soil = Image.new("RGBA", (64, 64), "#a5825d")
d = ImageDraw.Draw(soil)
for _ in range(70):
    x, y = rng.randrange(64), rng.randrange(64)
    d.ellipse((x, y, x + 3, y + 1), rng.choice(["#ac8761", "#987650", "#a27e5c"]))
put(terrain, 7, grain(soil, 9))
roof = Image.new("RGBA", (64, 64), "#4d2322")
d = ImageDraw.Draw(roof)
for y in range(-8, 64, 8):
    for x in range(-16 + (y % 16), 64, 16):
        d.rounded_rectangle(
            (x, y, x + 15, y + 10),
            3,
            rng.choice(["#a8472a", "#bb5632", "#aa452b", "#9e3f29"]),
            "#572722",
        )
        d.line((x + 2, y + 2, x + 2, y + 7, x + 4, y + 8, x + 11, y + 8), "#ed9150")
        d.line((x + 13, y + 1, x + 13, y + 7), "#773026", 2)
put(terrain, 16, grain(roof, 7))
shade = ImageEnhance.Brightness(roof.transpose(Image.Transpose.FLIP_TOP_BOTTOM)).enhance(0.61)
put(terrain, 25, shade)
ridge = shade.copy()
ridge.paste(roof.crop((0, 32, 64, 64)), (0, 32))
d = ImageDraw.Draw(ridge)
for x in range(0, 64, 16):
    d.rectangle((x, 24, x + 15, 41), "#502021")
    d.rectangle((x, 24, x + 14, 36), "#bc5934")
    d.rectangle((x, 25, x + 14, 28), "#ffba71")
    d.line((x, 24, x, 36), "#83372b", 2)
put(terrain, 26, ridge)
chimney = shade.copy()
d = ImageDraw.Draw(chimney)
d.polygon([(10, 12), (43, 12), (63, 26), (63, 61), (10, 49)], "#361f21")
for y in range(12, 49, 9):
    d.rectangle((10, y, 42, y + 8), "#92553c", "#462b29")
    d.line((19 + y % 2 * 11, y, 19 + y % 2 * 11, y + 8), "#432724", 2)
    d.rectangle((35, y, 42, y + 8), "#59352b")
d.rectangle((5, 5, 47, 22), "#e8b477", "#362027", 3)
d.rectangle((12, 10, 40, 17), "#251b20")
put(terrain, 27, chimney)
gable = Image.new("RGBA", (64, 64), "#ce995e")
d = ImageDraw.Draw(gable)
for x in (0, 58):
    d.rectangle((x, 0, x + 5, 63), "#492820")
d.line((0, 63, 32, 0, 63, 63), "#69402b", 6)
put(terrain, 28, gable)
font = ImageFont.truetype("DejaVuSans-Bold.ttf", 24)
for number in range(7):
    wall = Image.new("RGBA", (64, 64), "#e1ba80")
    d = ImageDraw.Draw(wall)

    def timber(box):
        x, y, r, b = box
        d.rectangle(box, "#673c26", "#301e18")
        d.line((x + 1, b - 1, x + 1, y + 1, r - 1, y + 1), "#a77542")

    for x in (0, 58):
        timber((x, 19, x + 5, 63))
    timber((0, 57, 63, 63))
    timber((0, 20, 63, 27))
    wall.paste(roof.crop((0, 0, 64, 22)))
    if number:
        d.rounded_rectangle((12, 22, 51, 66), 7, "#40251d", "#201515", 2)
        for x in range(17, 48, 6):
            d.rectangle((x, 27, x + 4, 62), "#98562b")
        if number == 1:
            put(terrain, 18, wall)
        d.rectangle((15, 26, 48, 53), "#26181b", "#e6b658", 2)
        d.text((32, 39), str(number), fill="#ffe596", font=font, anchor="mm")
        d.ellipse((39, 55, 43, 59), "#ffce60")
    else:
        d.rectangle((17, 30, 46, 54), "#382527", "#895028", 2)
        for x in (21, 33):
            for y in (34, 43):
                d.rectangle((x, y, x + 9, y + 6), "#ed9339")
                d.rectangle((x, y + 3, x + 9, y + 6), "#ffd577")
        timber((13, 53, 50, 56))
        for x in (7, 47):
            timber((x, 30, x + 9, 52))
        # A braced plaster bay breaks up long runs of identical windows.
        bay = wall.copy()
        b = ImageDraw.Draw(bay)
        b.rectangle((6, 28, 57, 56), "#d8aa70")
        b.line((6, 28, 31, 55, 57, 28), "#603522", 7)
        b.rectangle((29, 27, 35, 57), "#48251b")
        put(terrain, 29, bay)
    put(terrain, 18 + number if number else 17, grain(wall, 6))
save(terrain, "terrain")
contact = Image.new("RGB", (8 * 172, 35 * 93), "#191925")
d = ImageDraw.Draw(contact)
font = ImageFont.truetype("DejaVuSans.ttf", 11)
for i, (_, name, *_) in enumerate(rows):
    x, y = i % 8 * 172, i // 8 * 93
    if (i + i // 8) % 2:
        d.rectangle((x, y, x + 171, y + 92), "#292838")
    j = indices[i]
    u, v = j % 4 * 64, j // 4 * 64
    sprite = entities.crop((u, v, u + 64, v + 64))
    assert sprite.getbbox() and sprite.getpixel((0, 0))[3] < 100
    contact.paste(sprite, (x + 54, y + 1), sprite)
    d.text((x + 6, y + 5), str(i), font=font, fill="#cb9b62")
    d.text((x + 86, y + 78), name, font=font, anchor="mm", fill="white")
contact.quantize(256, dither=Image.Dither.NONE).save(docs / "screenshots/creatures.png")
audit_path = docs / "graphics.md"
marker = "<!-- generated audit -->"
intro = audit_path.read_text().split(marker)[0]
from collections import Counter

counts = Counter(line.split("|")[5] for line in audit)
audit_path.write_text(
    intro
    + marker
    + "\n\n"
    + ", ".join(f"{v} {k}" for k, v in counts.items())
    + ".\n\n| ID | Template | Old 2D and board | Old first-person | Assessment | Current cell and design |\n|---:|---|---|---|---|---|\n"
    + "\n".join(audit)
    + "\n"
)
