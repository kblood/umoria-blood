#!/usr/bin/env python3
"""Play a fresh UMoria campaign using terminal input and verify the victory screen."""

import argparse
import hashlib
import json
import random
import re
import tempfile
from collections import Counter, deque
from pathlib import Path

from campaign_gear import ARMOR, GEAR_TYPES, LIGHT_SLOT, PACK_SLOTS, fingerprint, sale_candidate, upgrade
from campaign_navigation import FloorNavigation
from campaign_prayers import PRAYERS, prayer_selection
from campaign_tactics import (
    STAT_DRAIN_MESSAGES, UNSEEN_KILL, UNSEEN_SWING, UnseenCombat, retreat_step, visible_target,
)
from playtest_bot import (
    DEFAULT_BINARY,
    DIRS_8,
    KEY_FOR_DELTA,
    MAP_COLS,
    MAP_ROWS,
    PROJECT_ROOT,
    SIDEBAR,
    TuiSession,
    bfs_map,
    choose_action,
    classify_cell,
    do_save,
    exit_from_end_screen,
    parse_screen,
    quit_from_playing_and_verify,
)

STORES = {"1": "General Store", "2": "Armory", "3": "Weaponsmith", "4": "Temple", "5": "Alchemy Shop"}
STARTER_WEAPONS = ("Broad Sword", "Broadsword", "Longsword", "Morningstar", "Mace", "Spear", "Small Sword")
ARMORY_GROUPS = (
    (23, ("Metal Cap", "Hard Leather Cap", "Soft Leather Cap"), 42),
    (27, ("Set of Gauntlets", "Set of Leather Gloves"), 28),
    (30, ("Hard Leather Boots", "Soft Leather Boots"), 34),
    (26, ("Small Metal Shield", "Medium Leather Shield", "Small Leather Shield"), 100),
    (25, ("Hard Studded Leather", "Hard Leather Armor", "Soft Studded Leather", "Soft Leather Armor", "Robe"), 110),
)
HEALING_POTION = r"Cure (?:Critical|Serious|Light) Wounds|(?<!\w)Healing(?!\w)"
SAFE_FOOD = r"Rations? of Food|Elvish Waybread|Hard Biscuits?|Slime Molds?\b(?! Juice)|Beef Jerky|Fine Ale|Fine Wine"
RECALL_SCROLL = r"Word[- ]of[- ]Recall"
RECALL_STORES = ("5", "4")
RECALL_STARTING_RESERVE = 25
RECALL_PROVISION_RESERVE = 45
RECALL_ESCAPE_RESERVE = 35
RECALL_EQUIPMENT_RESERVE = RECALL_STARTING_RESERVE + RECALL_ESCAPE_RESERVE + 10
LOW_LIGHT_RESERVE = 3000
LIGHT_REPLACEMENT_FUEL = 40
ESCAPE_SCROLLS = ("teleport_scroll", "phase_door", "teleport_level_scroll")
TRAVEL_FOOD = r"Rations? of Food|Elvish Waybread"
HEALING_ITEMS = ("healing_potion", "cure_critical_potion", "cure_serious_potion", "cure_light_potion")
CONFUSION_POTIONS = HEALING_ITEMS[:-1]
FOOD_ANTIDOTES = ("cure_poison_food", "waybread")
ANTIDOTES = (*FOOD_ANTIDOTES, "neutralize_poison", "cure_critical_potion", "healing_potion", "slow_poison")
TRADE_MESSAGES = {"buy": ("bought", "items_bought"), "sell": ("sold", "items_sold")}
MOVEMENT_REASONS = (
    "approach_store", "stairs", "explore", "stuck", "item", "attack", "backtrack", "probe_unseen",
    "retreat_from_combat", "retreat_blind", "avoid_umber_hulk", "retreat_from_life_drain",
    "retreat_from_stat_drain", "retreat_from_poison", "leave_drain_floor", "seek_gold",
    "retreat_from_summoner", "approach_search_tile", "explore_before_search",
    "seek_food_for_resupply", "continue_corridor",
)


def nearby_enemy(hud):
    row, col = hud["player"]
    grid = hud["map"]
    return any(
        0 <= row + dr < len(grid) and 0 <= col + dc < len(grid[0])
        and classify_cell(*grid[row + dr][col + dc]) == "monster"
        for dr, dc, _ in DIRS_8
    )


def adjacent_molds(hud):
    row, col = hud["player"]
    return [
        (row + dr, col + dc) for dr, dc, _ in DIRS_8
        if 0 <= row + dr < MAP_ROWS and 0 <= col + dc < MAP_COLS
        and hud["map"][row + dr][col + dc][0] == "m"
    ]


class Campaign:
    def __init__(
        self, session, seed, save_path, sample_every, basic_loadout=False, train=False, recall_kit=False,
        throw_oil=False, poison_kit=False, escape_kit=False, retreat_to_stairs=False, provision_recall=False,
    ):
        self.session = session
        self.save_path = save_path
        self.sample_every = sample_every
        self.rng = random.Random(seed)
        self.train = train
        self.recall_kit = recall_kit
        self.provision_recall = provision_recall
        self.recall_kit_fallback = False
        self.throw_oil = throw_oil
        self.poison_kit = poison_kit
        self.escape_kit = escape_kit
        self.retreat_to_stairs = retreat_to_stairs
        self.basic_loadout = basic_loadout
        self.navigation = {}
        self.floor = FloorNavigation()
        self.unseen = UnseenCombat()
        self.recent_damage = deque(maxlen=3)
        self.last_combat_hp = None
        self.last_combat_xp = None
        self.last_life_drain = -100
        self.last_drain_position = None
        self.last_stat_drain = -100
        self.last_stat_drain_position = None
        self.last_poison_surge = -100
        self.last_combat_summon = -100
        self.stat_retreat_step = False
        self.pursuer_direction = None
        self.disengage_until = -1
        self.disengage_reason = "retreat_from_stat_drain"
        self.retreat_until = -1
        self.retreat_tiles = Counter()
        self.last_nearby_enemies = ()
        self.last_enemy_sighting = -100
        self.last_hulks = ()
        self.last_hulk_sighting = -100
        self.combat_withdrawals = []
        self.combat_escapes = []
        self.life_drain_hits = []
        self.pending_escape = None
        self.pending_stair = None
        self.arrival_stair = None
        self.floor_retries = Counter()
        self.return_to = None
        self.ascent_recovery_depth = None
        self.ascent_recoveries = []
        self.blind_return_until = -1
        self.blind_return_path = []
        self.troll_escape_visit = None
        self.troll_escape_depths = set()
        self.beetle_escape_visit = None
        self.beetle_escape_count = 0
        self.actions = Counter()
        self.outcomes = Counter({action: 0 for action in (
            "food_pickups_after_pack_clear",
            "blind_resupply_withdrawals",
            "descended_stairs", "picked_up_item", "restored_hp_by_resting", "food_eaten",
            "items_used", "spells_cast", "items_bought", "items_sold",
            "walked_dungeon_steps",
            "doors_bashed_open",
            "lights_replaced",
            "ascended_stairs", "regenerated_stalled_floors",
            "gear_equipped", "healing_potions_used",
            "town_resupply_returns",
            "recall_scrolls_used",
            "recall_arrivals_in_town",
            "unseen_melee_feedback", "unseen_kills", "detection_potions_used", "phase_scrolls_used",
            "detection_scrolls_used",
            "poison_remedies_used", "poison_remedies_effective", "combat_retreat_ascents",
            "heroism_potions_used", "sleep_scrolls_used", "mapping_scrolls_used",
            "armor_enchants_used", "slow_wand_charges_used",
            "dungeon_gear_upgrades", "identify_scrolls_used", "recall_returns_to_dungeon",
            "spell_cast_turns", "prayers_learned", "oil_flasks_thrown",
            "rations_stolen", "phase_scrolls_used_to_escape_food_thief",
            "combat_escape_scrolls_used",
            "food_restock_failures",
            "rest_avoided_while_poisoned", "unseen_poison_contacts",
            "confusion_remedies_used", "confusion_remedies_effective",
            "life_drain_retreat_ascents",
            "stat_drain_retreat_ascents",
            "unseen_stat_drain_contacts",
            "confusion_wand_charges_used", "pursuers_confused",
            "trap_detection_scrolls_used", "teleport_traps_triggered", "trap_doors_triggered", "secret_doors_found",
            "combat_poison_surges",
            "poison_molds_identified",
            "combat_summons_observed",
            "traps_disarmed",
            "pickup_refusals", "pack_slots_freed", "light_swap_refusals",
        )})
        self.floor_actions = {}
        self.floor_views = {}
        self.floor_visible = {}
        self.tiles_by_visit = {}
        self.positions_by_visit = {}
        self.visit = (0, 0)
        self.last_sample_action = -sample_every
        self.last_sample_visit = None
        self.game_turn = None
        self.light_fuel = {}
        self.packed_light = 0
        self.pack_slots_used = 0
        self.disposable_pack_slots = []
        self.pickup_refused = set()
        self.food_pickup_retry = None
        self.food_pickup_attempted = set()
        self.drop_refused = set()
        self.discarded = {}
        self.light_swap_refused = False
        self.food_remaining = None
        self.safe_food = None
        self.safe_food_slots = {}
        self.packed_nutrition = 0
        self.travel_food = False
        self.resupply = False
        self.resupply_reptile_wand_attempted = False
        self.recall_countdown = 0
        self.detect_invisible_countdown = 0
        self.poison_countdown = 0
        self.confusion_countdown = 0
        self.afraid_countdown = 0
        self.heroism_countdown = 0
        self.bless_countdown = 0
        self.heat_resistance_countdown = 0
        self.tactical_items = {}
        self.tactical_counts = {}
        self.pending_tactical = None
        self.pending_gear = None
        self.gear = {}
        self.gear_dirty = True
        self.attributes = (10, 10)
        self.first_unidentified = None
        self.rejected_gear = set()
        self.return_with_recall = False
        self.recall_travel_depth = None
        self.recall_journeys = []
        self.future_recall_budget = 0
        self.recall_quote = None
        self.recall_offers = {}
        self.recall_scouting = recall_kit
        self.recall_reserve_attempted = set()
        self.food_restock_retry_turn = 0
        self.restocking = False
        self.prayers = {}
        self.last_prayer_turn = {}
        self.last_study_turn = -100
        self.pending_prayer = None
        self.prayer_results = Counter()
        self.tactical_cooldown = -10
        self.last_recall_attempt = -100
        self.last_light_attempt = -10
        self.sample_count = 0
        self.events = []
        self.last_action_reason = None
        self.trades = []
        self.equipment = []
        self.action_log = None
        self.town_shops = list(RECALL_STORES if recall_kit else "1" if basic_loadout else "13425" if poison_kit else "13245")
        if escape_kit and not (recall_kit or basic_loadout):
            self.town_shops.remove("5")
            self.town_shops.insert(1, "5")
        self.town_layout = [[(" ", None) for _ in range(MAP_COLS)] for _ in range(MAP_ROWS)]
        self.max_depth = 0
        self.depth = 0
        self.max_level = 1
        self.max_xp = 0
        self.min_hp = None
        self.max_ac = 0
        self.last_rest = None
        self.last_food_attempt = -100
        self.last_teleport_trap = None
        self.last_trap_door = None
        self.last_terrain_growth = 0
        self.last_heal_attempt = -100
        self.last_ration_theft = None
        self.food_losses = []
        self.resupply_trips = []

    def press(self, key, reason):
        before_trade = parse_screen(self.session.screen) if reason in TRADE_MESSAGES else None
        if not self.session.send(key):
            raise RuntimeError(f"No frame after {key!r} ({reason})")
        self.actions[reason] += 1
        self.last_action_reason = reason
        self.floor_actions.setdefault(self.depth, Counter())[reason] += 1
        hud = parse_screen(self.session.screen)
        if self.action_log is not None:
            self.action_log.write(json.dumps({
                "action": self.actions.total(), "depth": self.depth, "reason": reason, "key": key,
                "hp": hud["hp"], "max_hp": hud["max_hp"], "level": hud["level"],
                "gold": hud["gold"], "food": self.food_remaining, "safe_food": self.safe_food,
                "town_shops": "".join(self.town_shops), "restocking": self.restocking,
                "store": next((name for name in STORES.values() if hud["rows"][1][SIDEBAR:].strip().startswith(name)), None),
                "message": hud["message"][:100],
            }) + "\n")
        if before_trade is not None:
            self.record_trade(reason, before_trade, hud)
        return hud

    def record_trade(self, reason, before, after):
        verb, counter = TRADE_MESSAGES[reason]
        message = after["message"]
        details = re.fullmatch(rf"You {verb} (.+) for (\d+) gold\.", message)
        if not details or "[ESC to leave]" not in after["footer"]:
            return
        gold = int(details[2])
        delta = -gold if reason == "buy" else gold
        if before["gold"] is None or after["gold"] != before["gold"] + delta:
            return
        if gold == 0 and self.store_stock(before) == self.store_stock(after):
            return
        store = after["rows"][1][SIDEBAR:].strip().removesuffix("Asking").rstrip()
        item = details[1].removeprefix("& ").replace("~", "")
        self.trades.append({
            "action": self.actions.total(), "type": reason, "store": store,
            "item": item, "gold": gold, "message": message,
        })
        self.outcomes[counter] += 1
        self.gear_dirty = True

    def find_town_tile(self, hud, symbol):
        self.remember_town(hud)
        grid = self.town_layout
        cells = [["wall" if ch in "123456" and ch != symbol else classify_cell(ch, fg) for ch, fg in row]
                 for row in grid]
        start = hud["player"]
        dist, steps = bfs_map(cells, start)
        destinations = [pos for pos in steps if grid[pos[0]][pos[1]][0] == symbol]
        if not destinations:
            return None
        row, col = steps[min(destinations, key=dist.get)]
        return KEY_FOR_DELTA[(row - start[0], col - start[1])]

    def remember_town(self, hud):
        # The town uses a fixed layout. Preserve storefronts and streets when
        # a later visit only shows the tiles near the currently equipped light.
        for r, line in enumerate(hud["map"]):
            for c, (ch, fg) in enumerate(line):
                if ch not in " @" and classify_cell(ch, fg) != "monster":
                    self.town_layout[r][c] = ch, fg

    @staticmethod
    def store_stock(hud):
        return [
            (entry[1], entry[2], int(entry[3]))
            for row in hud["rows"][2:-2]
            if (entry := re.match(r"\s*([a-x])\)\s+(.*?)\s+(\d+)\s*$", row[SIDEBAR:]))
        ]

    def buy_from_stock(self, hud, preferences, budget):
        stock = self.store_stock(hud)
        for preference in preferences:
            for slot, item, price in stock:
                if price <= budget and re.search(preference, item, re.IGNORECASE):
                    prior_trades = len(self.trades)
                    result = self.press(slot, "buy")
                    if len(self.trades) > prior_trades:
                        return result, re.sub(r"^\d+ ", "", item)
                    return result, None
        return hud, None

    def remember_recall_offer(self, hud, door):
        price = min(
            (price for _, item, price in self.store_stock(hud) if re.search(RECALL_SCROLL, item, re.IGNORECASE)),
            default=None,
        )
        if price is None:
            self.recall_offers.pop(door, None)
        else:
            self.recall_offers[door] = price
        self.recall_quote = min(self.recall_offers.values(), default=None)

    def finish_recall_scout(self, hud):
        self.recall_scouting = False
        if self.recall_quote is None or self.recall_quote > (hud["gold"] or 0) - RECALL_STARTING_RESERVE:
            self.recall_kit_fallback = True
            self.town_shops = list("1342" if self.poison_kit else "1324")
        else:
            merchant = min(self.recall_offers, key=self.recall_offers.get)
            self.town_shops = [merchant, "2"] + (["4"] if merchant != "4" else [])
            if self.escape_kit and merchant != "5":
                self.town_shops.append("5")

    def buy_recall(self, hud, door, reserve):
        for _ in range(max(0, 2 - self.tactical_counts.get("word_of_recall", 0))):
            hud, bought = self.buy_from_stock(hud, [RECALL_SCROLL], (hud["gold"] or 0) - reserve)
            if not bought:
                break
        self.remember_recall_offer(hud, door)
        return hud

    def shop(self, hud):
        door = self.town_shops[0] if self.town_shops else None
        if door and hud["rows"][1][SIDEBAR:].strip().startswith(STORES[door]):
            self.town_shops.pop(0)
            if door in RECALL_STORES:
                self.remember_recall_offer(hud, door)
            if self.recall_scouting:
                if not self.town_shops:
                    self.finish_recall_scout(hud)
                self.press("\x1b", "leave_store_after_survey")
                return
            if self.restocking:
                slot = sale_candidate(self.gear, self.attributes, door)
                if slot is not None and self.press("\n", "sell_menu")["kind"] == "item_prompt":
                    hud = self.press(chr(ord("a") + slot), "sell")
            recall_restock = self.provision_recall and self.restocking and self.return_with_recall
            cash_hold = self.future_recall_budget if recall_restock else 0
            escape_reserve = RECALL_ESCAPE_RESERVE if (
                recall_restock and not any(item in self.tactical_items for item in ESCAPE_SCROLLS)
            ) else 0
            buying_recall = self.restocking or (self.recall_kit and not self.recall_kit_fallback)
            if (door == "4" and buying_recall) or (door == "5" and (buying_recall or not self.escape_kit)):
                reserve = RECALL_STARTING_RESERVE if self.recall_kit else 30
                if (recall_restock and not cash_hold and self.recall_quote is not None
                        and not self.tactical_counts.get("word_of_recall") and self.safe_food >= 2
                        and self.packed_light + self.light_fuel.get(LIGHT_SLOT, 0) >= 1000
                        and (hud["gold"] or 0) < self.recall_quote + reserve):
                    reserve = 0
                prior_trades = len(self.trades)
                hud = self.buy_recall(hud, door, reserve + cash_hold)
                if (self.restocking and self.return_with_recall and not self.tactical_counts.get("word_of_recall")
                        and len(self.trades) == prior_trades and any(shop in RECALL_STORES for shop in self.town_shops)):
                    self.press("\x1b", "leave_store")
                    return
            if door == "1":
                if not self.restocking:
                    shortage = 1 if self.basic_loadout else 3
                else:
                    shortage = min(5, max(0, 6 - self.safe_food))
                food_bought = 0
                reserve = 0 if self.restocking else 50
                recall_needed = max(0, 2 - self.tactical_counts.get("word_of_recall", 0)) if recall_restock else 1
                recall_purchase_budget = (self.recall_quote or 0) * recall_needed + cash_hold
                recall_budget = recall_purchase_budget + max(escape_reserve, RECALL_STARTING_RESERVE)
                budget_for_return = (self.restocking and (self.recall_kit or recall_restock) and self.return_with_recall
                                     and self.recall_quote and (hud["gold"] or 0) >= recall_budget)
                for _ in range(shortage):
                    if budget_for_return and self.safe_food + food_bought >= 2:
                        reserve = max(reserve, recall_budget)
                    hud, item = self.buy_from_stock(hud, [r"Rations? of Food", r"Elvish Waybread"], (hud["gold"] or 0) - reserve)
                    if not item:
                        break
                    food_bought += 1
                if self.restocking and not self.safe_food and not food_bought:
                    self.outcomes["food_restock_failures"] += 1
                    self.food_restock_retry_turn = self.game_turn + 200
                light_reserve = self.packed_light + (self.light_fuel.get(LIGHT_SLOT, 0) if recall_restock else 0)
                if not self.restocking or light_reserve < 6000:
                    torch_reserve = max(50, recall_budget) if budget_for_return and recall_restock else 50
                    if self.restocking and self.packed_light + self.light_fuel.get(LIGHT_SLOT, 0) < LOW_LIGHT_RESERVE:
                        # A return scroll does not help the next expedition if
                        # the bot runs out of light before finding more fuel.
                        torch_reserve = recall_purchase_budget if budget_for_return and recall_restock else 0
                    hud, _ = self.buy_from_stock(hud, [r"Wooden Torch"], (hud["gold"] or 0) - torch_reserve)
                if self.throw_oil:
                    flask_target = 8 if self.restocking else 5
                    oil_reserve = max(100, recall_budget) if budget_for_return and recall_restock else 100 + cash_hold
                    for _ in range(max(0, flask_target - self.tactical_counts.get("oil_flask", 0))):
                        hud, item = self.buy_from_stock(hud, [r"Flasks? of Oil"], (hud["gold"] or 0) - oil_reserve)
                        if not item:
                            break
            elif door == "2":
                groups = ARMORY_GROUPS if 25 in self.gear else (ARMORY_GROUPS[-1], *ARMORY_GROUPS[:-1])
                gold = hud["gold"] or 0
                recall_funded = self.recall_quote is not None and gold >= self.recall_quote
                defensive_restock = (
                    recall_restock and self.safe_food >= 2
                    and (self.tactical_counts.get("word_of_recall", 0) >= 2 or not recall_funded)
                )
                reserve = (10 if defensive_restock else 65) + cash_hold
                for slot, goods, limit in groups:
                    if slot not in self.gear or (slot == 25 and not self.restocking):
                        if defensive_restock and slot == 30:
                            goods = (*goods, "Soft Leather Shoes")
                        hud, _ = self.buy_from_stock(hud, goods, min(limit, (hud["gold"] or 0) - reserve))
            elif door == "3" and not self.restocking:
                hud, _ = self.buy_from_stock(hud, STARTER_WEAPONS, min(145, (hud["gold"] or 0) - 65))
            elif door == "4":
                priest_class = self.prayers.get("class")
                if (priest_class in (2, 5) and ((self.train and priest_class == 2)
                        or (hud["level"] or 0) >= (5 if priest_class == 2 else 11))
                        and not any(pages & (1 << 13) for pages in self.prayers["books"].values())):
                    hud, _ = self.buy_from_stock(hud, [r"Words of Wisdom"], (hud["gold"] or 0) - 25 - cash_hold)
                if (self.restocking or self.poison_kit) and not any(self.tactical_counts.get(item, 0) for item in ANTIDOTES):
                    reserve = 40 if self.restocking else 85
                    hud, remedy = self.buy_from_stock(
                        hud, [r"Neutralize Poison", r"Cure Critical Wounds"], (hud["gold"] or 0) - reserve - cash_hold,
                    )
                else:
                    remedy = None
                for purchase in range((0 if remedy else 1) if cash_hold else 3):
                    priority = [r"Cure Critical Wounds", r"Cure Serious Wounds", HEALING_POTION] if self.restocking else [HEALING_POTION]
                    reserve = 85 if self.poison_kit and not self.restocking and not self.recall_kit else 25
                    if self.restocking and purchase == 0 and self.safe_food and not any(
                        self.tactical_counts.get(item, 0) for item in HEALING_ITEMS
                    ):
                        reserve = 10
                    if "5" in self.town_shops:
                        reserve = max(reserve, escape_reserve)
                    hud, item = self.buy_from_stock(
                        hud, priority, min(150 if self.restocking else 65, (hud["gold"] or 0) - reserve - cash_hold),
                    )
                    if not item:
                        break
            elif door == "5":
                prioritize_antidote = self.restocking or self.poison_kit
                if prioritize_antidote and not any(self.tactical_counts.get(item, 0) for item in ANTIDOTES):
                    reserve = 10 if self.restocking and self.safe_food else 65
                    hud, _ = self.buy_from_stock(hud, [r"Slow Poison"], (hud["gold"] or 0) - reserve - cash_hold)
                if self.escape_kit or self.restocking:
                    quantity = sum(self.tactical_counts.get(item, 0) for item in ESCAPE_SCROLLS)
                    reserve = 25 if self.restocking or (self.recall_kit and not self.recall_kit_fallback) else 100
                    if recall_restock and self.safe_food >= 2 and self.tactical_counts.get("word_of_recall", 0) >= 2:
                        reserve = 10
                    for _ in range(max(0, (1 if cash_hold else 2) - quantity)):
                        hud, item = self.buy_from_stock(
                            hud, [r"^Teleport$", r"Phase Door"], (hud["gold"] or 0) - reserve - cash_hold,
                        )
                        if not item:
                            break
                elif not self.recall_kit:
                    hud, _ = self.buy_from_stock(hud, [r"Phase Door"], (hud["gold"] or 0) - 20)
                if (not self.recall_kit and not self.escape_kit) or self.restocking:
                    supplies_and_reserves = [(r"Detect Invisible", 10), (r"^Identify$", 35)]
                    if not prioritize_antidote:
                        supplies_and_reserves.insert(1, (r"Slow Poison", 10))
                    for supplies, reserve in supplies_and_reserves:
                        hud, _ = self.buy_from_stock(hud, [supplies], (hud["gold"] or 0) - reserve - cash_hold)
        self.press("\x1b", "leave_store")

    def improve_gear(self, hud):
        candidate = upgrade(self.gear, self.attributes, self.rejected_gear)
        if candidate is not None:
            slot, target = candidate
            item = self.gear[slot]
            before = self.press("w", "equip_menu")
            if before["kind"] == "item_prompt":
                self.press(chr(ord("a") + slot), "equip")
                self.pending_gear = target, fingerprint(item), self.depth
                self.gear_dirty = True
            else:
                self.rejected_gear.add(fingerprint(item))
            return True
        can_read = not any(state in hud["rows"][-1] for state in ("Blind", "Confused"))
        if (self.depth and can_read and self.game_turn >= self.tactical_cooldown and "identify_scroll" in self.tactical_items
                and self.first_unidentified and self.first_unidentified[1] in GEAR_TYPES):
            self.apply_tactical("r", "identify_scroll", "identify_gear", "identify_scrolls_used")
            return True
        return False

    def apply_pack_item(self, pattern, command, reason):
        inventory = self.press("i", "inventory")
        if inventory["kind"] != "inventory":
            raise RuntimeError("Opening inventory did not show the inventory screen")
        visible_slot = re.search(
            rf"^\s*([a-v])\) .*?(?:{pattern})",
            "\n".join(row[SIDEBAR:] for row in inventory["rows"]), re.MULTILINE | re.IGNORECASE,
        )
        self.press("\x1b", "close_inventory")
        slot = visible_slot[1] if visible_slot else None
        if slot is None and command == "E":
            # The terminal inventory can clip the end of a full pack.
            slot = next((chr(ord("a") + index) for index, name in self.safe_food_slots.items()
                         if re.search(pattern, name, re.IGNORECASE)), None)
        if slot is not None and self.press(command, f"{reason}_menu")["kind"] == "item_prompt":
            return self.press(slot, reason)
        return None

    def eat(self, pattern=SAFE_FOOD):
        after = self.apply_pack_item(pattern, "E", "eat")
        if after and ("That tasted good." in after["message"]
                      or (after["kind"] == "playing" and not self.hungry(after))):
            self.outcomes["food_eaten"] += 1
            self.outcomes["items_used"] += 1

    @staticmethod
    def hungry(hud):
        return hud["rows"][-1].strip().startswith(("Hungry", "Weak", "Faint"))

    def observe(self, hud):
        depth = hud["depth"]
        if depth != self.depth:
            previous_depth = self.depth
            self.events.append({
                "action": self.actions.total(), "from": previous_depth, "to": depth,
                "action_reason": self.last_action_reason, "message": hud["message"],
                "arrival_hp": hud["hp"], "max_hp": hud["max_hp"],
                "poison_turns_before_action": self.poison_countdown,
            })
            # Hunger and other end-of-turn messages can hide the trap message.
            if previous_depth and depth == previous_depth + 1 and (
                hud["message"] == "You fell through a trap door!" or self.last_action_reason in MOVEMENT_REASONS
            ):
                self.last_trap_door = self.game_turn, depth
                self.outcomes["trap_doors_triggered"] += 1
            if (self.retreat_to_stairs and previous_depth >= 20 and depth == previous_depth - 1
                    and (self.poison_countdown or hud["hp"] * 4 < hud["max_hp"] * 3)):
                self.return_to = None
                self.ascent_recovery_depth = depth
                self.ascent_recoveries.append({
                    "action": self.actions.total(), "depth": depth,
                    "hp": hud["hp"], "poison_turns": self.poison_countdown, "status": "started",
                })
            self.depth = depth
            # Dungeon layouts are regenerated on entry. Town uses a fixed seed.
            self.visit = (depth, len(self.events) if depth else 0)
            self.max_depth = max(self.max_depth, depth)
            self.navigation.clear()
            self.floor = FloorNavigation()
            self.last_terrain_growth = self.game_turn or 0
            self.unseen = UnseenCombat()
            self.recent_damage.clear()
            self.last_combat_hp = None
            self.last_combat_xp = None
            self.last_life_drain = -100
            self.last_drain_position = None
            self.last_stat_drain = -100
            self.last_stat_drain_position = None
            self.last_poison_surge = -100
            self.last_combat_summon = -100
            self.stat_retreat_step = False
            self.pursuer_direction = None
            self.disengage_until = -1
            self.retreat_until = -1
            self.retreat_tiles.clear()
            self.blind_return_until = -1
            self.blind_return_path.clear()
            self.last_nearby_enemies = ()
            self.last_enemy_sighting = -100
            self.last_hulks = ()
            self.last_hulk_sighting = -100
            self.pickup_refused.clear()
            self.food_pickup_retry = None
            self.food_pickup_attempted.clear()
            self.drop_refused.clear()
            self.discarded.clear()
            self.last_ration_theft = None
            self.pending_stair = None
            if depth:
                self.restocking = False
            if self.recall_countdown > 0 and previous_depth and not depth and (
                hud["message"] == "You feel yourself yanked upwards!" or self.recall_countdown == 1
            ):
                self.outcomes["recall_arrivals_in_town"] += 1
                self.recall_journeys.append({
                    "action": self.actions.total(), "from": previous_depth, "to": depth,
                    "scrolls_remaining": self.tactical_counts.get("word_of_recall", 0),
                })
            if self.recall_travel_depth is not None:
                if previous_depth == 0 and depth == self.recall_travel_depth and self.recall_countdown > 0:
                    self.outcomes["recall_returns_to_dungeon"] += 1
                    self.recall_journeys.append({
                        "action": self.actions.total(), "from": previous_depth, "to": depth,
                        "scrolls_remaining": self.tactical_counts.get("word_of_recall", 0),
                    })
                self.recall_travel_depth = None
        self.max_level = max(self.max_level, hud["level"] or 0)
        self.max_xp = max(self.max_xp, hud["exp"] or 0)
        self.min_hp = hud["hp"] if self.min_hp is None else min(self.min_hp, hud["hp"])
        self.max_ac = max(self.max_ac, hud["ac"] or 0)
        if not depth:
            self.remember_town(hud)

        # Count distinct terrain observations, independent of creatures, loot,
        # messages and player glyph. A scrolling view is not a map coordinate.
        terrain = " #%:+'<>^"
        view = "".join(ch if ch in terrain else "." for row in hud["map"] for ch, _ in row)
        signature = hashlib.blake2b(view.encode("ascii"), digest_size=16).digest()
        self.floor_views.setdefault(depth, set()).add(signature)
        self.floor_visible[depth] = max(self.floor_visible.get(depth, 0), len(view) - view.count(" "))

    def sample(self, hud):
        # A normal save exposes the turn counter and coordinates without advancing
        # the game. Keep the pre-save HUD for decisions that depend on the message.
        ok, save, _, details = do_save(self.session, self.save_path)
        if not ok:
            raise RuntimeError(f"Could not sample campaign progress: {', '.join(details)}")
        row, col, _ = map(int, save["pos"].split(","))
        height, width = (66, 198) if self.depth else (MAP_ROWS, MAP_COLS)
        top = min(max(0, row - MAP_ROWS // 2), height - MAP_ROWS)
        left = min(max(0, col - MAP_COLS // 2), width - MAP_COLS)
        if save["depth"] != self.depth or hud["player"] != (row - top, col - left):
            raise RuntimeError("Save coordinates disagree with the terminal map")
        if self.arrival_stair is not None:
            if self.depth:
                self.floor.terrain[(row, col)] = self.arrival_stair
                if self.arrival_stair == "down_stair":
                    self.floor.stairs.add((row, col))
            self.arrival_stair = None
        attempt = self.floor.attempt if self.stat_retreat_step else None
        self.stat_retreat_step = False
        self.pursuer_direction = None
        if self.depth:
            known_cells = len(self.floor.terrain)
            stepped = self.floor.observe(
                (row, col), (top, left), hud["map"], (height, width), confused=self.confusion_countdown > 0,
                message=hud["message"],
            )
            if len(self.floor.terrain) > known_cells:
                self.last_terrain_growth = save["turn"]
            reacted = self.unseen.observe((row, col), save["turn"], hud["message"], self.floor.terrain)
            if stepped or reacted:
                self.outcomes["walked_dungeon_steps"] += 1
            self.outcomes["unseen_melee_feedback"] += bool(UNSEEN_SWING.match(hud["message"]))
            self.outcomes["unseen_kills"] += bool(UNSEEN_KILL.match(hud["message"]))
        if self.pending_tactical:
            item, outcome, before = self.pending_tactical
            if save["tactical_counts"].get(item, 0) < before:
                self.outcomes[outcome] += 1
                self.outcomes["items_used"] += 1
                if item == "phase_door" and outcome in ("phase_scrolls_used_to_escape_food_thief", "combat_escape_scrolls_used"):
                    self.outcomes["phase_scrolls_used"] += 1
                if outcome == "combat_escape_scrolls_used" and self.pending_escape:
                    escape = self.pending_escape
                    escape.update(
                        to_depth=self.depth, to_position=(row, col), hp_after=hud["hp"],
                        visible_enemy_adjacent=nearby_enemy(hud),
                    )
                    self.combat_escapes.append(escape)
                    if escape["from_position"] != (row, col) or escape["from_depth"] != self.depth:
                        self.recent_damage.clear()
                        self.retreat_until = -1
                        self.last_enemy_sighting = -100
                        self.last_nearby_enemies = ()
                        self.last_hulk_sighting = -100
                        self.last_hulks = ()
                        self.last_life_drain = -100
                        self.last_stat_drain = -100
                        self.last_poison_surge = -100
                        self.last_combat_summon = -100
                        self.disengage_until = -1
                elapsed = save["turn"] - self.game_turn
                if item in (*FOOD_ANTIDOTES, "cure_confusion_food"):
                    self.outcomes["food_eaten"] += 1
                if outcome == "poison_remedies_used" and save["poison_countdown"] < self.poison_countdown - elapsed:
                    self.outcomes["poison_remedies_effective"] += 1
                if outcome == "confusion_remedies_used" and save["confusion_countdown"] < self.confusion_countdown - elapsed:
                    self.outcomes["confusion_remedies_effective"] += 1
                if item == "confuse_wand" and hud["message"].endswith(" looks confused."):
                    self.outcomes["pursuers_confused"] += 1
                    self.disengage_until = save["turn"] + 16
            self.pending_tactical = None
            self.pending_escape = None
        self.positions_by_visit.setdefault(self.visit, set()).add((row, col))
        self.tiles_by_visit.setdefault(self.visit, set()).update(
            (top + r, left + c)
            for r, line in enumerate(hud["map"])
            for c, (ch, _) in enumerate(line) if ch != " "
        )
        self.last_sample_action = self.actions.total()
        self.last_sample_visit = self.visit
        elapsed = save["turn"] - self.game_turn if self.game_turn is not None else 0
        loss = self.last_combat_hp - hud["hp"] if self.last_combat_hp is not None else 0
        if self.depth and elapsed == 1:
            poison_added = save["poison_countdown"] - self.poison_countdown
            if loss > 0:
                self.recent_damage.append((save["turn"], loss))
            if loss > 0 and poison_added > 0 and hud["message"] == "You feel very sick.":
                # Mold glyphs are stationary. Remember the squares that
                # exposed us to poison and detour around their melee range.
                for r, c in adjacent_molds(hud):
                    position = top + r, left + c
                    if position not in self.floor.poison_molds:
                        self.floor.poison_molds.add(position)
                        self.outcomes["poison_molds_identified"] += 1
            if (loss > 4 and poison_added > 0
                    and hud["message"] == "You feel very sick." and not nearby_enemy(hud)):
                self.unseen.note_contact(save["turn"])
                self.outcomes["unseen_poison_contacts"] += 1
            # Ninjas can add another large dose on the very next turn.
            dangerous_poison = save["poison_countdown"] >= hud["hp"] or hud["message"].startswith("The Ninja ")
            if (loss > 4 and poison_added >= 18 and dangerous_poison
                    and (nearby_enemy(hud) or self.unseen.active(save["turn"]))):
                self.last_poison_surge = save["turn"]
                self.outcomes["combat_poison_surges"] += 1
            if loss > 0 and hud["message"] in STAT_DRAIN_MESSAGES:
                drainer_unseen = not nearby_enemy(hud)
                if drainer_unseen:
                    self.unseen.note_contact(save["turn"])
                    self.outcomes["unseen_stat_drain_contacts"] += 1
                # With a wand available, withdraw early enough to use it
                # before a visible attacker drains more stats.
                if drainer_unseen or "confuse_wand" in save["tactical_items"]:
                    self.note_stat_drain(save["turn"], (row, col), attempt)
        self.last_combat_hp = hud["hp"]
        xp = hud["exp"]
        # Another event can replace the drain message before the HUD redraws.
        if self.depth and xp is not None and self.last_combat_xp is not None and xp < self.last_combat_xp:
            if elapsed > 1 and loss > 0:
                # The engine can process several enemy turns before control
                # returns after paralysis. Preserve that burst for escape decisions.
                self.recent_damage.append((save["turn"], loss))
            if self.last_drain_position is not None and save["turn"] - self.last_life_drain <= 12:
                self.floor.mark_drain(self.last_drain_position, "life_drain")
                self.floor.mark_drain((row, col), "life_drain")
            self.last_life_drain = save["turn"]
            self.last_drain_position = (row, col)
            self.life_drain_hits.append({
                "action": self.actions.total(), "depth": self.depth, "turn": save["turn"],
                "xp_lost": self.last_combat_xp - xp, "hp": hud["hp"], "position": (row, col),
                "elapsed_turns": elapsed, "hp_lost": max(0, loss),
            })
        self.last_combat_xp = xp
        self.game_turn = save["turn"]
        if self.depth and hud["message"].endswith((" magically summons a monster!", " magically summons an undead!")):
            self.last_combat_summon = self.game_turn
            self.outcomes["combat_summons_observed"] += 1
        if self.depth and hud["message"] == "You hit a teleport trap!":
            self.last_teleport_trap = self.game_turn, self.depth
            self.outcomes["teleport_traps_triggered"] += 1
        if (self.depth and hud["message"] == "It got at your rations!" and self.safe_food is not None
                and save["safe_food_in_pack"] < self.safe_food):
            lost = self.safe_food - save["safe_food_in_pack"]
            self.last_ration_theft = self.game_turn
            self.outcomes["rations_stolen"] += lost
            self.food_losses.append({
                "action": self.actions.total(), "depth": self.depth, "food_items_lost": lost,
                "food_remaining": save["food_remaining"], "packed_nutrition": save["packed_nutrition"],
            })
        self.light_fuel = save["light_fuel"]
        if save["pack_slots_used"] < self.pack_slots_used:
            self.pickup_refused.clear()
            self.light_swap_refused = False
        self.pack_slots_used = save["pack_slots_used"]
        self.disposable_pack_slots = save["disposable_pack_slots"]
        self.packed_light = save["packed_light_fuel"]
        self.food_remaining = save["food_remaining"]
        self.safe_food = save["safe_food_in_pack"]
        self.safe_food_slots = save.get("safe_food_slots", {})
        self.packed_nutrition = save["packed_nutrition"]
        self.travel_food = save["travel_food_in_pack"]
        self.recall_countdown = save["recall_countdown"]
        self.detect_invisible_countdown = save["detect_invisible_countdown"]
        self.poison_countdown = save["poison_countdown"]
        self.confusion_countdown = save["confusion_countdown"]
        self.afraid_countdown = save["afraid_countdown"]
        self.heroism_countdown = save["heroism_countdown"]
        self.bless_countdown = save["bless_countdown"]
        self.heat_resistance_countdown = save["heat_resistance_countdown"]
        self.tactical_items = save["tactical_items"]
        self.tactical_counts = save["tactical_counts"]
        self.gear = save["gear"]
        self.attributes = save["strength_and_dexterity"]
        self.first_unidentified = save["first_unidentified_item"]
        self.prayers = save["prayers"]
        if self.pending_prayer:
            before, self.pending_prayer = self.pending_prayer, None
            prayer = before["prayer"]
            elapsed = save["turn"] - before["turn"]
            if elapsed > 0:
                self.outcomes["spell_cast_turns"] += 1
                prayer_worked = self.prayers["worked"] & ~before["worked"] & (1 << prayer)
                effects = (
                    prayer in (1, 10, 18, 23, 27) and hud["message"] == "You feel better."
                    or prayer in (2, 11) and self.bless_countdown > before["bless"]
                    or prayer == 3 and before["afraid"] > elapsed and not self.afraid_countdown
                    or prayer == 9 and before["position"] is not None and (row, col) != before["position"]
                    or prayer == 13 and self.safe_food > before["food"]
                    or prayer == 15 and self.heat_resistance_countdown > before["heat"]
                    or prayer in (7, 16) and self.poison_countdown < max(0, before["poison"] - elapsed)
                    or prayer == 6 and hud["message"] == "You sense the presence of something!"
                    or prayer in (17, 28) and (hud["message"].endswith(" is hit.") or hud["message"].startswith("You have slain "))
                )
                if prayer_worked or effects:
                    self.outcomes["spells_cast"] += 1
                    self.prayer_results[PRAYERS[prayer][0]] += 1
        self.gear_dirty = False
        if self.pending_gear:
            target, item_id, depth = self.pending_gear
            worn = self.gear.get(target)
            if worn and fingerprint(worn) == item_id:
                self.outcomes["gear_equipped"] += 1
                self.outcomes["dungeon_gear_upgrades"] += bool(depth)
                name = worn["name"].removeprefix("& ").replace("~", "")
                self.equipment.append({"action": self.actions.total(), "depth": depth, "slot": target, "name": name})
            else:
                self.rejected_gear.add(item_id)
            self.pending_gear = None
        self.sample_count += 1

    def note_stat_drain(self, turn, position, attempt):
        if self.last_stat_drain_position is not None and turn - self.last_stat_drain <= 12:
            self.floor.mark_drain(self.last_stat_drain_position, "stat_drain")
            self.floor.mark_drain(position, "stat_drain")
        self.last_stat_drain = turn
        self.last_stat_drain_position = position
        if (attempt and attempt[0] == position and not self.confusion_countdown
                and self.floor.terrain.get(attempt[1]) in ("floor", "item", "gold", "up_stair", "down_stair")):
            row, col = position
            self.pursuer_direction = KEY_FOR_DELTA.get((attempt[1][0] - row, attempt[1][1] - col))

    def make_pack_space(self, slot=None):
        if self.pack_slots_used < PACK_SLOTS or self.floor.position in self.drop_refused:
            return False
        if slot is None:
            slot = next(iter(self.disposable_pack_slots), None)
        if slot is None:
            slot = sale_candidate(self.gear, self.attributes, "3")
        if slot is None:
            slot = sale_candidate(self.gear, self.attributes, "2")
        if slot is None or self.press("d", "drop_menu")["kind"] != "item_prompt":
            return False
        after = self.press(chr(ord("a") + slot), "drop_for_pack_space")
        if after["message"].startswith("You dropped "):
            self.outcomes["pack_slots_freed"] += 1
            self.discarded[self.floor.position] = after["message"].removeprefix("You dropped ").removesuffix(".")
            self.gear_dirty = True
        else:
            self.drop_refused.add(self.floor.position)
        return True

    def recover_food_pickup(self, hud):
        if (self.safe_food or self.food_remaining >= 7000 or nearby_enemy(hud)
                or self.unseen.active(self.game_turn) or self.confusion_countdown):
            self.food_pickup_retry = None
            return False

        position = self.floor.position
        if self.food_pickup_retry is not None:
            food, drop = self.food_pickup_retry
            if position == drop:
                if self.pack_slots_used < PACK_SLOTS:
                    self.food_pickup_retry = None
                    row, col = position
                    key = next(key for dr, dc, key in DIRS_8 if (row + dr, col + dc) == food)
                    self.move_route(key, food, "item")
                    return True
                if self.make_pack_space():
                    return True
                spare_lights = [slot for slot in self.light_fuel if slot < PACK_SLOTS]
                if len(spare_lights) >= 2 and self.make_pack_space(min(spare_lights, key=self.light_fuel.get)):
                    return True
            self.food_pickup_retry = None
            return False

        refused = re.fullmatch(r"You can't carry (.+)\.", hud["message"])
        if position in self.food_pickup_attempted or not refused or not re.search(SAFE_FOOD, refused[1], re.IGNORECASE):
            return False
        self.food_pickup_attempted.add(position)
        row, col = position
        options = [(row + dr, col + dc, key) for dr, dc, key in DIRS_8
                   if self.floor.terrain.get((row + dr, col + dc)) == "floor"
                   and not self.floor.blocked[position, (row + dr, col + dc)]]
        if not options:
            return False
        # The food occupies this square, so drop the spare item on an empty
        # neighbor and return. Prefer the tile we just crossed safely.
        preferred = self.floor.trail[-2] if len(self.floor.trail) >= 2 else None
        y, x, key = min(options, key=lambda tile: (tile[:2] != preferred, self.floor.visits[tile[:2]]))
        self.food_pickup_retry = (position, (y, x))
        self.move_route(key, (y, x), "backtrack")
        return True

    def replace_light(self):
        if self.light_fuel.get(LIGHT_SLOT, 0) > LIGHT_REPLACEMENT_FUEL or self.game_turn - self.last_light_attempt < 10:
            return False
        spares = {slot: fuel for slot, fuel in self.light_fuel.items()
                  if slot < PACK_SLOTS and fuel > LIGHT_REPLACEMENT_FUEL}
        if not spares:
            return False
        self.last_light_attempt = self.game_turn
        if self.light_swap_refused:
            return self.make_pack_space()
        slot = max(spares, key=spares.get)
        menu = self.press("w", "wear_menu")
        if menu["kind"] != "item_prompt":
            return True
        after = self.press(chr(ord("a") + slot), "replace_light")
        if "You are using " in after["message"]:
            self.outcomes["lights_replaced"] += 1
            self.outcomes["items_used"] += 1
        elif after["message"] == "You will have to drop something first.":
            self.outcomes["light_swap_refusals"] += 1
            self.light_swap_refused = True
        return True

    def progress(self, won):
        trade_gold = Counter()
        trade_lots_by_item = {"buy": Counter(), "sell": Counter()}
        for trade in self.trades:
            trade_gold[trade["type"]] += trade["gold"]
            trade_lots_by_item[trade["type"]][trade["item"]] += 1
        return {
            "max_depth": self.max_depth,
            "max_character_level": self.max_level,
            "max_xp": self.max_xp,
            "min_hp": self.min_hp,
            "max_displayed_ac": self.max_ac,
            "actions_total": self.actions.total(),
            "movement_keys_sent": sum(self.actions[reason] for reason in MOVEMENT_REASONS),
            "game_turn_at_last_sample": self.game_turn,
            "food_remaining_at_last_sample": self.food_remaining,
            "safe_food_in_pack_at_last_sample": self.safe_food,
            "packed_nutrition_at_last_sample": self.packed_nutrition,
            "equipped_light_fuel_at_last_sample": self.light_fuel.get(LIGHT_SLOT, 0),
            "packed_light_fuel_at_last_sample": self.packed_light,
            "progress_samples": self.sample_count,
            "sampled_discovered_tiles": sum(map(len, self.tiles_by_visit.values())),
            "sampled_dungeon_tiles": sum(
                len(tiles) for (depth, _), tiles in self.tiles_by_visit.items() if depth > 0
            ),
            "sampled_player_positions": sum(map(len, self.positions_by_visit.values())),
            "actions": dict(self.actions),
            "confirmed_outcomes": dict(self.outcomes),
            "confirmed_trade_gold": {"spent": trade_gold["buy"], "earned": trade_gold["sell"]},
            "confirmed_trade_lots_by_item": {
                "bought": dict(trade_lots_by_item["buy"]), "sold": dict(trade_lots_by_item["sell"]),
            },
            "confirmed_trades": self.trades,
            "confirmed_prayers": dict(self.prayer_results),
            "equipment_upgrades": self.equipment,
            "depth_changes": self.events,
            "food_losses": self.food_losses,
            "resupply_trips": self.resupply_trips,
            "recall_journeys": self.recall_journeys,
            "combat_withdrawals": self.combat_withdrawals,
            "ascent_recoveries": self.ascent_recoveries,
            "combat_escapes": self.combat_escapes,
            "life_drain_hits": self.life_drain_hits,
            "recall_kit_fallback": self.recall_kit_fallback,
            "last_recall_offers": {STORES[door]: price for door, price in self.recall_offers.items()},
            "floor_observations": {
                depth: {
                    "distinct_terrain_views": len(views),
                    "max_known_cells_in_one_view": self.floor_visible[depth],
                    "sampled_discovered_tiles": sum(
                        len(tiles) for (level, _), tiles in self.tiles_by_visit.items() if level == depth
                    ),
                    "actions": dict(self.floor_actions.get(depth, {})),
                }
                for depth, views in sorted(self.floor_views.items())
            },
            "milestones": {
                "buy_an_item": self.outcomes["items_bought"] > 0,
                "sell_an_item": self.outcomes["items_sold"] > 0,
                "leave_town": self.max_depth >= 1,
                "descend_past_first_dungeon_floor": self.max_depth >= 2,
                "explore_multiple_dungeon_floors": sum(
                    depth > 0 and len(views) > 1 for depth, views in self.floor_views.items()
                ) >= 2,
                **{f"reach_depth_{depth}": self.max_depth >= depth for depth in (5, 10, 25, 50)},
                "gain_experience": self.max_xp > 0,
                "gain_a_character_level": self.max_level > 1,
                "defeat_balrog": won,
            },
        }

    def retreat_from_deep_group(self, hud):
        depth = self.depth
        if not self.retreat_to_stairs or depth < 28 or self.resupply:
            return False
        adjacent = nearby_enemy(hud)
        low_health = hud["hp"] * 4 < hud["max_hp"] * 3

        if depth >= 29 and self.beetle_escape_count < 2:
            if adjacent and low_health and visible_target(hud, max_distance=2, glyph="K"):
                self.beetle_escape_visit = self.visit
            if self.beetle_escape_visit == self.visit and not self.confusion_countdown:
                if self.follow_combat_escape_route(hud, "ascend_from_beetle_group"):
                    return True
                self.retreat_until = self.game_turn + 3

        if depth in self.troll_escape_depths:
            return False
        contact = adjacent or hud["message"].startswith("The Troll ")
        if contact and low_health and visible_target(hud, max_distance=2, glyph="T"):
            self.troll_escape_visit = self.visit
        if self.troll_escape_visit != self.visit or self.confusion_countdown:
            return False
        return self.follow_combat_escape_route(hud, "ascend_from_troll_group")

    def follow_combat_escape_route(self, hud, ascent_reason):
        up = self.floor.route(self.rng, "up_stair")
        if up is None:
            return False
        key, target = up
        if key is None:
            if self.take_stair("<", ascent_reason):
                if ascent_reason == "ascend_from_beetle_group":
                    self.beetle_escape_count += 1
                else:
                    self.troll_escape_depths.add(self.depth)
                self.outcomes["combat_retreat_ascents"] += 1
            return True
        row, col = hud["player"]
        y, x = self.floor.position
        r, c = row + target[0] - y, col + target[1] - x
        if not (0 <= r < MAP_ROWS and 0 <= c < MAP_COLS) or classify_cell(*hud["map"][r][c]) == "monster":
            return False
        self.move_route(*up, "retreat_from_combat")
        return True

    def retreat_during_blind_resupply(self, hud):
        if "Blind" not in hud["rows"][-1] or self.confusion_countdown:
            return False
        # A later attack can overwrite the message that announced blindness.
        if self.blind_return_until == -1:
            self.blind_return_until = self.game_turn + 52
            self.blind_return_path = list(reversed(self.floor.trail))
            self.outcomes["blind_resupply_withdrawals"] += 1
        if self.game_turn > self.blind_return_until:
            return False

        up = self.floor.route(self.rng, "up_stair")
        if up is not None:
            if up[0] is None:
                if self.take_stair("<", "ascend_to_escape"):
                    self.outcomes["combat_retreat_ascents"] += 1
            else:
                self.move_route(*up, "retreat_blind")
            return True

        # Until we can see again, walk back through squares we already crossed.
        position = self.floor.position
        while self.blind_return_path and self.blind_return_path[0] == position:
            self.blind_return_path.pop(0)
        if self.blind_return_path:
            target = self.blind_return_path[0]
            y, x = position
            delta = target[0] - y, target[1] - x
            key = next((key for dy, dx, key in DIRS_8 if (dy, dx) == delta), None)
            if key is not None and not self.floor.blocked[position, target]:
                self.move_route(key, target, "retreat_blind")
                return True
        escape = retreat_step(
            hud, self.floor, remembered_enemies=self.last_nearby_enemies, retreat_tiles=self.retreat_tiles,
        )
        if escape is None:
            return False
        self.retreat_tiles[escape[1]] += 1
        self.move_route(*escape, "retreat_blind")
        return True

    def slow_reptile_during_resupply(self, hud):
        if (not 0 < self.depth <= 10 or self.resupply_reptile_wand_attempted
                or "slow_wand" not in self.tactical_items or self.confusion_countdown
                or "Blind" in hud["rows"][-1] or self.game_turn < self.tactical_cooldown):
            return False
        target = visible_target(hud, max_distance=2, glyph="R")
        if target is None:
            return False
        self.resupply_reptile_wand_attempted = True
        self.disengage_reason = "retreat_from_poison"
        self.apply_tactical(
            "z", "slow_wand", "slow_resupply_reptile", "slow_wand_charges_used", direction=target[2],
        )
        self.disengage_until = self.game_turn + 14
        self.retreat_until = self.disengage_until
        return True

    def step(self, hud):
        # Avoid refreshing poison from a known stationary mold on the way out.
        self.floor.avoid_poison_molds = self.resupply and self.poison_countdown > 0
        if self.resupply and self.depth and (
            self.slow_reptile_during_resupply(hud) or self.retreat_during_blind_resupply(hud)
        ):
            return
        if (self.depth and (self.food_pickup_retry is not None or self.floor.position in self.pickup_refused)
                and self.recover_food_pickup(hud)):
            return
        if self.retreat_from_deep_group(hud):
            return
        depth = self.depth
        recovering_after_ascent = depth == self.ascent_recovery_depth
        if recovering_after_ascent and not self.poison_countdown and hud["hp"] * 4 >= hud["max_hp"] * 3:
            self.ascent_recovery_depth = None
            recovering_after_ascent = False
            self.ascent_recoveries.append({
                "action": self.actions.total(), "depth": depth,
                "hp": hud["hp"], "poison_turns": 0, "status": "recovered",
            })
        ready_to_descend = not self.train or (hud["level"] or 0) >= min(35, max(1, depth - 3))
        # A long return through regenerated floors can take more turns than a
        # hungry character has left, even if a ration is still in the pack.
        nutrition = self.food_remaining + self.packed_nutrition
        training_reserve = self.train and depth >= 4 and nutrition < min(18000, 1800 + 1000 * depth)
        recent_theft = self.last_ration_theft is not None and self.game_turn - self.last_ration_theft <= 8
        walkout_reserve = 1800 + 500 * depth
        theft_reserve = depth >= 5 and recent_theft and nutrition < walkout_reserve
        recall_count = self.tactical_counts.get("word_of_recall", 0)
        if (self.provision_recall and recall_count == 1 and not self.recall_journeys and 0 < depth <= 3
                and len(self.floor.visits) < 300 and nutrition >= 10_000):
            # Collect more gold where the character can still fight and walk out safely.
            ready_to_descend = False
        needs_early_recall = (recall_count == 1 and depth >= 2) or (recall_count == 0 and depth == 1)
        reserve_trip = (self.recall_kit and not self.provision_recall and needs_early_recall
                        and recall_count not in self.recall_reserve_attempted and self.recall_quote
                        and (hud["gold"] or 0) >= self.recall_quote + 45)
        if reserve_trip:
            self.recall_reserve_attempted.add(recall_count)
        provision_trip = False
        if self.provision_recall and depth and not self.resupply and recall_count == 1 and self.recall_quote is not None:
            target_gold = 2 * self.recall_quote + RECALL_PROVISION_RESERVE
            missing_armor = sum(slot not in self.gear for slot in (23, 26, 27, 30))
            if missing_armor >= 3 and nutrition >= 9000:
                # With food still available, leave spending room for defense
                # and the next Recall instead of returning with an empty purse.
                target_gold = 3 * self.recall_quote + RECALL_EQUIPMENT_RESERVE
            provision_trip = (hud["gold"] or 0) >= target_gold
        food_trip = self.food_remaining < 7000 and self.safe_food == 0 and self.game_turn >= self.food_restock_retry_turn
        if self.provision_recall and depth >= 20 and not recall_count and nutrition < walkout_reserve:
            # A late walkout would cross many regenerated floors on an empty
            # pack. Keep looking for supplies in the dungeon.
            food_trip = False
        if depth and not self.resupply and (training_reserve or theft_reserve or reserve_trip or provision_trip or food_trip):
            self.begin_resupply(hud, recent_theft, provision_trip)
        if not depth and self.resupply:
            self.resupply = False
            self.restocking = True
            self.return_with_recall = self.max_depth >= (2 if self.recall_kit else 4)
            quote = self.recall_quote or 0
            self.future_recall_budget = (
                quote
                if self.provision_recall and quote
                and (hud["gold"] or 0) >= 3 * quote + RECALL_EQUIPMENT_RESERVE
                else 0
            )
            self.town_shops = list("15324")
            if self.recall_kit or self.provision_recall:
                merchants = sorted(RECALL_STORES, key=lambda door: self.recall_offers.get(door, float("inf")))
                # Food first: the General Store comes before Recall and escape
                # purchases, which otherwise spend the gold food needs.
                self.town_shops = ["1", *merchants, "3", "2"]
            self.outcomes["town_resupply_returns"] += 1
            self.resupply_trips[-1]["town_arrival_action"] = self.actions.total()
            self.resupply_trips[-1]["town_gold"] = hud["gold"]
            self.resupply_trips[-1]["future_recall_budget"] = self.future_recall_budget
        if self.return_to is not None:
            target_depth, self.return_to = self.return_to, None
            if target_depth == depth + 1 and self.take_stair(">", "return_to_floor"):
                self.outcomes["regenerated_stalled_floors"] += 1
            return
        if self.pending_stair is not None:
            ready = self.floor.position == self.pending_stair
            self.pending_stair = None
            if ready and ready_to_descend:
                self.take_stair(">", "descend")
                return
        while depth == 0 and self.town_shops:
            row, col = hud["player"]
            if (self.restocking and self.town_shops[0] == "1"
                    and self.packed_light + self.light_fuel.get(LIGHT_SLOT, 0) < LOW_LIGHT_RESERVE
                    and self.town_layout[row][col][0] == "."):
                spent_light = next((slot for slot, fuel in self.light_fuel.items()
                                    if slot < PACK_SLOTS and fuel <= LIGHT_REPLACEMENT_FUEL), None)
                if spent_light is not None and self.make_pack_space(spent_light):
                    return
            key = self.find_town_tile(hud, self.town_shops[0])
            if key is not None:
                self.press(key, "approach_store")
                return
            self.town_shops.pop(0)
            if self.recall_scouting and not self.town_shops:
                self.finish_recall_scout(hud)
        if not depth and self.recall_countdown and not nearby_enemy(hud):
            self.press(".", "wait_for_recall")
            return
        if not depth and self.return_with_recall:
            backup_ready = not self.provision_recall or recall_count >= 2
            if self.provision_recall and backup_ready and not nearby_enemy(hud) and self.improve_gear(hud):
                return
            self.return_with_recall = False
            if (backup_ready and (self.safe_food or self.food_remaining >= 2000)
                    and self.read_recall(hud, destination=self.max_depth)):
                return
        adjacent = nearby_enemy(hud)
        unseen = bool(depth and self.unseen.active(self.game_turn))
        damage = sum(loss for turn, loss in self.recent_damage if turn > self.game_turn - 3)
        under_pressure = damage * 4 >= hud["max_hp"]
        row, col = hud["player"]
        # The color display reserves 'U' for the Umber Hulk.
        close_hulks = [
            (r, c)
            for r in range(max(0, row - 2), min(row + 3, MAP_ROWS))
            for c in range(max(0, col - 2), min(col + 3, MAP_COLS))
            if hud["map"][r][c][0] == "U"
        ] if depth >= 16 else []
        if close_hulks:
            y, x = self.floor.position
            self.last_hulks = tuple((y + r - row, x + c - col) for r, c in close_hulks)
            self.last_hulk_sighting = self.game_turn
        elif self.last_hulks and self.game_turn - self.last_hulk_sighting <= 3:
            y, x = self.floor.position
            close_hulks = [
                (row + my - y, col + mx - x) for my, mx in self.last_hulks
                if 0 < max(abs(my - y), abs(mx - x)) <= 4
            ]
        # All three Vampire variants share this glyph.
        vampires = [
            (r, c)
            for r in range(max(0, row - 2), min(row + 3, MAP_ROWS))
            for c in range(max(0, col - 2), min(col + 3, MAP_COLS))
            if hud["map"][r][c][0] == "V"
        ] if depth >= 20 else []
        recent_life_drain = self.game_turn - self.last_life_drain <= 4
        life_drain_threat = bool(vampires) or recent_life_drain
        disengaging = self.game_turn <= self.disengage_until
        stat_drain_threat = self.game_turn - self.last_stat_drain <= 8 or (
            disengaging and self.disengage_reason == "retreat_from_stat_drain"
        )
        poison_threat = self.poison_countdown > 0 and (
            self.game_turn - self.last_poison_surge <= 8
            or disengaging and self.disengage_reason == "retreat_from_poison"
        )
        molds = []
        if depth and self.floor.poison_molds:
            y, x = self.floor.position
            molds = [
                (r, c) for r, c in adjacent_molds(hud)
                if (y + r - row, x + c - col) in self.floor.poison_molds
            ]
            poison_threat = poison_threat or bool(molds)
        summon_threat = self.game_turn - self.last_combat_summon <= 8
        dangerous_contact = life_drain_threat or stat_drain_threat or poison_threat or summon_threat
        if depth and self.confusion_countdown > 1 and (adjacent or unseen or close_hulks):
            cure = next((name for name in ("cure_confusion_food", *CONFUSION_POTIONS) if name in self.tactical_items), None)
            if cure and self.game_turn >= self.tactical_cooldown:
                command = "E" if cure == "cure_confusion_food" else "q"
                self.apply_tactical(command, cure, "treat_confusion", "confusion_remedies_used")
                return
        escape_urgent = (
            hud["hp"] * 4 <= hud["max_hp"]
            or under_pressure and hud["hp"] * 4 <= hud["max_hp"] * 3
            or adjacent and self.game_turn == self.last_combat_summon
        )
        if depth and (adjacent or unseen or dangerous_contact) and escape_urgent and self.read_escape(hud, damage):
            return
        if (depth >= 20 and adjacent and hud["hp"] * 3 <= hud["max_hp"]
                and self.game_turn >= self.tactical_cooldown and "sleep_scroll" in self.tactical_items
                and not any(state in hud["rows"][-1] for state in ("Blind", "Confused"))
                and any(0 <= row + dr < MAP_ROWS and 0 <= col + dc < MAP_COLS
                        and hud["map"][row + dr][col + dc][0] == "K" for dr, dc, _ in DIRS_8)):
            self.apply_tactical("r", "sleep_scroll", "read_sleep_scroll", "sleep_scrolls_used")
            self.retreat_until = self.game_turn + 8
            return
        if (depth >= 20 and adjacent and not under_pressure and not dangerous_contact
                and not self.heroism_countdown and self.game_turn >= self.tactical_cooldown
                and damage * 6 >= hud["max_hp"] and hud["hp"] * 2 > hud["max_hp"]
                and hud["hp"] * 4 <= hud["max_hp"] * 3 and self.game_turn > self.retreat_until):
            potion = next((name for name in ("super_heroism_potion", "heroism_potion")
                           if name in self.tactical_items), None)
            if potion is not None:
                self.apply_tactical("q", potion, "quaff_heroism", "heroism_potions_used")
                self.retreat_until = self.game_turn + 8
                return
        if depth and hud["hp"] * 2 < hud["max_hp"] and self.game_turn - self.last_heal_attempt >= 3:
            potion = next((name for name in HEALING_ITEMS
                           if name in self.tactical_items), None)
            if potion is not None:
                self.last_heal_attempt = self.game_turn
                self.apply_tactical("q", potion, "quaff_healing", "healing_potions_used")
                return
        blind = "Blind" in hud["rows"][-1]
        if depth and adjacent:
            row, col = hud["player"]
            y, x = self.floor.position
            self.last_nearby_enemies = tuple(
                (y + dr, x + dc) for dr, dc, _ in DIRS_8
                if 0 <= row + dr < MAP_ROWS and 0 <= col + dc < MAP_COLS
                and classify_cell(*hud["map"][row + dr][col + dc]) == "monster"
            )
            self.last_enemy_sighting = self.game_turn
        unseen_drain = recent_life_drain and not adjacent and not vampires
        if depth and (unseen or unseen_drain or adjacent or self.poison_countdown) and self.use_tactical_item(
            hud, unseen or unseen_drain, adjacent,
        ):
            return
        if (depth and "confuse_wand" in self.tactical_items and not blind and not self.confusion_countdown
                and self.game_turn >= self.tactical_cooldown and hud["message"] in STAT_DRAIN_MESSAGES):
            target = visible_target(hud, max_distance=2, glyph="n")
            if target:
                self.disengage_reason = "retreat_from_stat_drain"
                self.apply_tactical(
                    "z", "confuse_wand", "confuse_visible_drainer", "confusion_wand_charges_used", direction=target[2],
                )
                return
        if (self.resupply and adjacent and hud["message"] == "You are enveloped in flames!"
                and "slow_wand" in self.tactical_items and not blind and not self.confusion_countdown
                and self.game_turn >= self.tactical_cooldown and self.game_turn > self.retreat_until):
            target = visible_target(hud, max_distance=1, glyph="P")
            if target:
                self.disengage_reason = "retreat_from_combat"
                self.apply_tactical(
                    "z", "slow_wand", "slow_fire_giant", "slow_wand_charges_used", direction=target[2],
                )
                self.retreat_until = self.game_turn + 8
                return
        if (depth >= 15 and adjacent and "slow_wand" in self.tactical_items and not blind
                and not self.confusion_countdown and self.game_turn >= self.tactical_cooldown
                and self.game_turn > self.retreat_until and damage * 8 >= hud["max_hp"]
                and len(self.last_nearby_enemies) >= 2):
            target = visible_target(hud, max_distance=1, glyph="T") or visible_target(hud, max_distance=1)
            if target:
                self.apply_tactical(
                    "z", "slow_wand", "slow_group_pursuer", "slow_wand_charges_used", direction=target[2],
                )
                self.retreat_until = self.game_turn + 8
                return
        if self.pursuer_direction and "confuse_wand" in self.tactical_items and not self.confusion_countdown:
            self.disengage_reason = "retreat_from_stat_drain"
            self.apply_tactical(
                "z", "confuse_wand", "confuse_pursuer", "confusion_wand_charges_used", direction=self.pursuer_direction,
            )
            return
        if (poison_threat and adjacent and not disengaging and not blind and not self.confusion_countdown
                and self.game_turn >= self.tactical_cooldown and "confuse_wand" in self.tactical_items
                and self.floor.route(self.rng, "up_stair") is None):
            target = visible_target(hud, max_distance=1)
            if target:
                self.disengage_reason = "retreat_from_poison"
                self.apply_tactical(
                    "z", "confuse_wand", "confuse_pursuer", "confusion_wand_charges_used", direction=target[2],
                )
                return
        # A thief can destroy several more rations before the next safe move.
        food_threat = depth >= 5 and recent_theft and nutrition < walkout_reserve + 10000 and (adjacent or unseen)
        if food_threat and "phase_door" in self.tactical_items and not any(
            state in hud["rows"][-1] for state in ("Blind", "Confused")
        ):
            self.apply_tactical("r", "phase_door", "phase_from_food_thief", "phase_scrolls_used_to_escape_food_thief")
            return
        if self.pray_if_useful(hud, adjacent or unseen):
            return
        if depth and self.throw_oil and not (adjacent or unseen or self.resupply) and self.throw_flask(hud):
            return
        # A Water Spirit can keep striking during a retreat. Focus it before
        # splitting attacks with a slower zombie.
        if (depth >= 25 and adjacent and not blind and not self.confusion_countdown
                and hud["hp"] * 5 >= hud["max_hp"] * 2
                and hud["message"] in ("The Water Spirit hits you.", "The Human Zombie hits you.")):
            spirit = visible_target(hud, max_distance=1, glyph="E")
            if spirit is not None:
                self.press(spirit[2], "attack_water_spirit")
                return
        pressured_by_ant_lion = (
            depth >= 20 and adjacent and hud["message"] == "The Giant Grey Ant Lion bites you."
            and hud["hp"] * 10 <= hud["max_hp"] * 9
        )
        pressured_by_unseen_touch = (
            depth >= 25 and unseen and not adjacent and hud["message"] == "It touches you."
        )
        if pressured_by_ant_lion or pressured_by_unseen_touch:
            self.disengage_until = self.game_turn + 24
            self.disengage_reason = "retreat_from_combat"
            self.retreat_until = self.disengage_until
        # Keep routing toward the stairs between sightings, after the normal
        # short retreat timer has expired.
        sustained_withdrawal = (
            self.disengage_reason == "retreat_from_combat" and self.game_turn <= self.disengage_until
        )
        withdrawing = self.game_turn <= self.retreat_until or sustained_withdrawal
        lost_sight = blind and self.game_turn - self.last_enemy_sighting <= 4
        blind_under_attack = blind and unseen and depth >= 20 and damage > 0
        if depth and (adjacent or unseen or lost_sight or close_hulks or dangerous_contact) and (
            withdrawing or food_threat or hud["hp"] * 3 < hud["max_hp"] or self.afraid_countdown
            or under_pressure or blind_under_attack or close_hulks or dangerous_contact
        ):
            if not withdrawing:
                self.retreat_tiles.clear()
            if not withdrawing and under_pressure:
                self.combat_withdrawals.append({
                    "action": self.actions.total(), "depth": depth, "hp": hud["hp"],
                    "max_hp": hud["max_hp"], "damage_last_three_turns": damage,
                })
            self.retreat_until = self.game_turn + 3
            withdrawing = True
        if depth and withdrawing and (adjacent or unseen or blind or close_hulks or dangerous_contact or disengaging):
            up = self.floor.route(self.rng, "up_stair")
            if up is not None and up[0] is None:
                left = self.leave_drain_floor() if self.floor.drain_danger else self.take_stair("<", "ascend_to_escape")
                if left:
                    self.outcomes["combat_retreat_ascents"] += 1
                return
            if disengaging and not adjacent and not blind and not self.confusion_countdown:
                # With the pursuer confused, use full routes, including doors
                # and unexplored paths, to leave the contact area.
                route = up if up is not None else self.floor.route(self.rng, "explore")
                if route is not None:
                    self.move_route(*route, self.disengage_reason)
                    return
            memory = self.last_nearby_enemies if lost_sight else ()
            giant_contact = depth >= 20 and adjacent and any(
                0 <= row + dr < MAP_ROWS and 0 <= col + dc < MAP_COLS
                and hud["map"][row + dr][col + dc][0] == "P" for dr, dc, _ in DIRS_8
            )
            escape = retreat_step(
                hud, self.floor, up[1] if up is not None else None, memory,
                prefer_exit=blind or dangerous_contact or pressured_by_ant_lion or (
                    self.retreat_to_stairs and (bool(close_hulks) or giant_contact)
                ),
                priority_enemies=close_hulks + vampires + molds, retreat_tiles=self.retreat_tiles,
            )
            if escape is not None:
                # Keep moving through renewed contact, but stop fleeing once
                # the pursuers have gone quiet even if blindness persists.
                recent_hit = any(turn > self.game_turn - 8 and loss >= 5 for turn, loss in self.recent_damage)
                if blind and (unseen or lost_sight or recent_hit):
                    self.retreat_until = self.game_turn + 3
                reason = "retreat_blind" if blind else "avoid_umber_hulk" if close_hulks else "retreat_from_combat"
                if life_drain_threat:
                    reason = "retreat_from_life_drain"
                elif stat_drain_threat:
                    reason = "retreat_from_stat_drain"
                    self.stat_retreat_step = True
                elif poison_threat:
                    reason = "retreat_from_poison"
                elif summon_threat:
                    reason = "retreat_from_summoner"
                self.retreat_tiles[escape[1]] += 1
                self.move_route(*escape, reason)
                return
            if (close_hulks or dangerous_contact) and self.read_escape(hud, damage):
                return
        if unseen and not adjacent and (depth >= 8 or hud["hp"] * 5 < hud["max_hp"] * 2):
            key = self.unseen.choose(self.floor.position, self.floor.terrain, self.floor.dimension)
            if key is not None:
                self.press(key, "probe_unseen")
                return
        safe_to_wait = not adjacent and not unseen and not (withdrawing and blind)
        if (depth >= 20 and safe_to_wait and not blind and not self.confusion_countdown
                and not withdrawing and self.game_turn >= self.tactical_cooldown
                and "mapping_scroll" in self.tactical_items and nutrition < 2500
                and not self.floor.stairs and not self.resupply):
            self.apply_tactical("r", "mapping_scroll", "read_mapping_scroll", "mapping_scrolls_used")
            return
        arrived_after_teleport_trap = (
            self.last_teleport_trap is not None and depth > self.last_teleport_trap[1]
            and self.game_turn - self.last_teleport_trap[0] <= 750
            and len(self.floor.visits) == 1 and self.floor.terrain.get(self.floor.position) == "up_stair"
        )
        just_fell_through_trap_door = (
            self.resupply and self.last_trap_door is not None and depth == self.last_trap_door[1]
            and self.game_turn - self.last_trap_door[0] <= 3
        )
        if (depth and safe_to_wait and not blind and not self.confusion_countdown
                and "trap_detection_scroll" in self.tactical_items
                and (arrived_after_teleport_trap or just_fell_through_trap_door)):
            self.apply_tactical("r", "trap_detection_scroll", "read_trap_scroll", "trap_detection_scrolls_used")
            return
        if safe_to_wait and not self.resupply and self.improve_gear(hud):
            return
        if (depth >= 10 and safe_to_wait and not self.resupply and not withdrawing
                and not blind and not self.confusion_countdown and self.game_turn >= self.tactical_cooldown):
            enchantment = next((name for name in ("greater_enchant_armor", "enchant_armor")
                                if name in self.tactical_items), None)
            if enchantment and any(slot >= PACK_SLOTS and item["type"] in ARMOR for slot, item in self.gear.items()):
                self.apply_tactical("r", enchantment, "enchant_armor", "armor_enchants_used")
                return
        if depth and safe_to_wait and self.replace_light():
            return
        # A dropped stack needs an empty square, so make room before
        # standing on a new item rather than after a refused pickup.
        if (depth and safe_to_wait and self.disposable_pack_slots
                and self.floor.terrain.get(self.floor.position) == "floor" and self.make_pack_space()):
            return
        hungry = self.hungry(hud)
        # On deep floors leave room for waybread when planning a travel meal.
        travel_meal_limit = 7000
        if recent_theft:
            travel_meal_limit = 7500 if "waybread" in self.tactical_items else 10000
        early_meal = depth >= 8 and safe_to_wait and self.travel_food and self.food_remaining <= travel_meal_limit
        # A thief can take the last ration on the very next approach. Eat
        # it at the first quiet opportunity, even on a shallow floor.
        protect_ration = (0 < depth < 8 and recent_theft and safe_to_wait
                          and self.travel_food and self.safe_food == 1)
        if ((hungry or early_meal or protect_ration) and (not adjacent or self.food_remaining <= 0)
                and self.safe_food and self.actions.total() - self.last_food_attempt >= 12):
            self.last_food_attempt = self.actions.total()
            self.eat(SAFE_FOOD if hungry else TRAVEL_FOOD)
            return
        if self.resupply and safe_to_wait and self.recall_countdown:
            self.press(".", "wait_for_recall")
            return
        mana, max_mana = hud["mana"] or 0, hud["max_mana"] or 0
        low_mana = self.prayers.get("class") in (2, 5) and max_mana >= 4 and mana * 2 < max_mana
        rest_at = (depth, hud["player"], hud["hp"], mana, hud["map"])
        if (not hungry and safe_to_wait and (hud["hp"] * 4 < hud["max_hp"] * 3 or low_mana)
                and rest_at != self.last_rest):
            if self.poison_countdown:
                # Poison disables health regeneration. Keep moving toward
                # safety or a cure instead of advancing the timer in place.
                self.outcomes["rest_avoided_while_poisoned"] += 1
            else:
                self.last_rest = rest_at
                after = self.press("R", "rest")
                if after["hp"] is not None and after["hp"] > hud["hp"]:
                    self.outcomes["restored_hp_by_resting"] += 1
                return

        if depth == 0 and safe_to_wait and self.restocking:
            row, col = hud["player"]
            if self.town_layout[row][col][0] == ">":
                if not self.take_stair(">", "descend_after_resupply"):
                    self.town_layout[row][col] = ".", None
                return
            key = self.find_town_tile(hud, ">")
            if key is not None:
                self.press(key, "stairs")
                return

        wants_food = not self.safe_food and self.food_remaining < 7000
        nearby_food = wants_food and bool(re.search(SAFE_FOOD, hud["message"], re.IGNORECASE))
        discarded = self.discarded.get(self.floor.position)
        allow_pickup = (self.floor.position not in self.pickup_refused and hud["message"] != f"You see {discarded} here."
                        and (not self.resupply or nearby_food))
        pickup = allow_pickup and re.match(r"^You see .+ here\.$", hud["message"])
        can_route = depth and not adjacent and not pickup
        can_disarm = safe_to_wait and not blind and not self.confusion_countdown
        route = None
        if can_route and self.resupply:
            up = self.floor.route(self.rng, "up_stair")
            if (up is None or depth > 3 or self.recall_kit) and self.actions.total() - self.last_recall_attempt >= 160:
                self.last_recall_attempt = self.actions.total()
                if self.read_recall(hud):
                    return
            if (depth <= 8 and can_disarm and not self.safe_food and self.food_remaining < 1600
                    and self.floor.food_tiles and self.floor.position not in self.floor.food_tiles):
                food_route = self.floor.route(
                    self.rng, "food", food_targets=self.floor.food_tiles - self.pickup_refused,
                )
                if food_route is not None and food_route[0] is not None:
                    self.move_route(*food_route, "seek_food_for_resupply")
                    return
            if (up is None and can_disarm and depth <= 5 and not self.safe_food
                    and nutrition < 3000 and len(self.floor.trail) >= 2):
                previous = self.floor.trail[-2]
                y, x = self.floor.position
                direction = y - previous[0], x - previous[1]
                target = y + direction[0], x + direction[1]
                key = KEY_FOR_DELTA.get(direction)
                if (key is not None and not self.floor.visits[target]
                        and self.floor.terrain.get(target) == "floor"
                        and not self.floor.blocked[self.floor.position, target]):
                    self.move_route(key, target, "continue_corridor")
                    return
            if up is None and depth <= 6 and not self.safe_food and nutrition < 5000:
                # Favor reachable exploration while food is scarce on the shallow return.
                frontier = self.floor.route(self.rng, "explore")
                if frontier is not None:
                    self.move_route(*frontier, "explore_before_search")
                    return
            if (up is None and can_disarm and self.game_turn > self.retreat_until
                    and self.game_turn - self.last_terrain_growth >= 80
                    and self.game_turn - self.last_enemy_sighting >= 10):
                # A low food reserve makes another blind exploration loop costly.
                search_perimeter = not self.safe_food and self.food_remaining < 5000
                goal = "search_perimeter" if search_perimeter else "search"
                search = self.floor.route(self.rng, goal)
                if search is not None:
                    key, target = search
                    if key is not None:
                        self.move_route(key, target, "approach_search_tile")
                    else:
                        self.floor.search_attempts[target] += 1
                        after = self.press("s", "search_for_exit")
                        if after["message"] == "You have found a secret door.":
                            self.outcomes["secret_doors_found"] += 1
                            if search_perimeter:
                                self.last_terrain_growth = self.game_turn
                    return
            if up is None:
                route = self.floor.route(self.rng, "explore")
                if route is None and can_disarm:
                    up = self.floor.route(self.rng, "up_stair", allow_traps=True)
                    if up is None:
                        route = self.floor.route(self.rng, "explore", allow_traps=True)
            if up is not None:
                key, target = up
                if key is not None:
                    self.move_route(key, target, "backtrack")
                else:
                    self.take_stair("<", "ascend_to_resupply")
                return
            if route is None and self.game_turn >= self.tactical_cooldown and "phase_door" in self.tactical_items:
                if not any(state in hud["rows"][-1] for state in ("Blind", "Confused")):
                    self.apply_tactical("r", "phase_door", "phase_to_find_exit", "phase_scrolls_used")
                    return
        elif can_route:
            if self.floor.drain_danger and depth < 50 and self.floor_retries[depth] < 3:
                up = self.floor.route(self.rng, "up_stair")
                if up is not None:
                    if up[0] is None:
                        self.leave_drain_floor()
                    else:
                        self.move_route(*up, "leave_drain_floor")
                    return
            if (self.recall_kit and self.recall_quote and recall_count < 2
                    and (recall_count == 1 or depth == 1) and recall_count not in self.recall_reserve_attempted
                    and any(kind == "gold" for kind in self.floor.terrain.values())):
                route = self.floor.route(self.rng, "gold")
            # Avoid actively seeking a descent during recovery. The fallback can
            # still take a nearby stair if staying would require more exploration.
            if route is None and (not ready_to_descend or not recovering_after_ascent):
                route = self.floor.route(self.rng, "down_stair" if ready_to_descend else "explore")
        if can_route and not self.resupply and route is None and depth < 50 and self.floor_retries[depth] < 3:
            up = self.floor.route(self.rng, "up_stair")
            if up is not None:
                key, target = up
                if key is not None:
                    self.move_route(key, target, "backtrack")
                else:
                    self.floor_retries[depth] += 1
                    if self.take_stair("<", "ascend_to_reset"):
                        self.return_to = depth
                return
        if can_route and not self.resupply and route is None and can_disarm:
            goal = "down_stair" if ready_to_descend else "explore"
            if goal != "down_stair" or not recovering_after_ascent:
                route = self.floor.route(self.rng, goal, allow_traps=True)
            if (route is None and self.provision_recall and recall_count and not self.recall_countdown
                    and self.game_turn - self.last_terrain_growth >= 250):
                self.begin_resupply(hud, recent_theft, False, stalled=True)
                self.read_recall(hud)
                return
        if route:
            key, target = route
            reason, stair = self.floor.step_info(target)
            if key is None:
                self.pending_stair = target
                return
            self.move_route(key, target, reason)
            if stair and not self.resupply and ready_to_descend:
                self.pending_stair = target
            return

        kind, key, meta = choose_action(hud, self.rng, self.navigation, avoid_traps=True, allow_pickup=allow_pickup)
        if kind != "key":
            raise RuntimeError(f"Can't navigate from screen {hud['kind']!r}")
        if depth:
            row, col = self.floor.position
            for dr, dc, movement in DIRS_8:
                if movement == key:
                    self.floor.attempt = ((row, col), (row + dr, col + dc))
                    if meta.get("step_on_stairs") and not self.resupply and ready_to_descend:
                        self.pending_stair = (row + dr, col + dc)
                    break
        after = self.press(key, meta["reason"])
        if meta["reason"] == "pickup":
            if re.match(r"^You have .+ \([a-v]\)\.", after["message"]):
                self.outcomes["picked_up_item"] += 1
                if self.floor.position in self.food_pickup_attempted and re.search(SAFE_FOOD, after["message"], re.IGNORECASE):
                    self.outcomes["food_pickups_after_pack_clear"] += 1
                    self.food_pickup_attempted.discard(self.floor.position)
            elif depth and after["message"].startswith("You can't carry "):
                self.outcomes["pickup_refusals"] += 1
                self.pickup_refused.add(self.floor.position)
        if not depth and meta.get("step_on_stairs") and after["kind"] == "playing" and after["depth"] == depth:
            self.take_stair(">", "descend")

    def begin_resupply(self, hud, recent_theft, provision_trip, *, stalled=False):
        self.resupply = True
        self.resupply_reptile_wand_attempted = False
        self.pending_stair = None
        self.return_to = None
        self.resupply_trips.append({
            "start_action": self.actions.total(), "start_depth": self.depth,
            "nutrition": self.food_remaining + self.packed_nutrition,
            "recent_ration_theft": recent_theft, "recall_provisioning": provision_trip,
            "gold": hud["gold"], "recall_scrolls": self.tactical_counts.get("word_of_recall", 0),
            "recall_quote": self.recall_quote, "stalled_floor": stalled,
        })

    def leave_drain_floor(self):
        cause = self.floor.drain_cause
        if not self.take_stair("<", f"ascend_from_{cause}"):
            return False
        self.outcomes[f"{cause}_retreat_ascents"] += 1
        if not self.resupply and 1 < self.depth < 50 and self.floor_retries[self.depth] < 3:
            self.floor_retries[self.depth] += 1
            self.return_to = self.depth
        return True

    def take_stair(self, key, reason):
        descending = key == ">"
        after = self.press(key, reason)
        if after["depth"] != self.depth + (1 if descending else -1):
            if self.floor.position is not None:
                self.floor.stairs.discard(self.floor.position)
                self.floor.terrain[self.floor.position] = "floor"
            return False
        self.outcomes["descended_stairs" if descending else "ascended_stairs"] += 1
        self.arrival_stair = "up_stair" if descending else "down_stair"
        return True

    def move_route(self, key, target, reason):
        if self.floor.terrain.get(target) == "trap" and self.floor.trap_attempts[target] < 3:
            self.floor.trap_attempts[target] += 1
            after = self.press("D", "disarm_trap")
            if after["kind"] == "dir_prompt":
                after = self.press(key, "disarm_direction")
            if "You have disarmed the trap." in after["message"]:
                self.outcomes["traps_disarmed"] += 1
            return
        edge = (self.floor.position, target)
        self.floor.attempt = edge
        if (self.resupply and 0 < self.depth <= 5 and self.floor.terrain.get(target) == "door"
                and target in self.floor.resistant_doors):
            self.floor.blocked[edge] = max(1, self.floor.blocked[edge])
        if not self.floor.should_bash(target):
            self.press(key, reason)
            return
        after = self.press("f", "bash")
        if after["kind"] == "dir_prompt":
            after = self.press(key, "bash_direction")
        if "The door crashes open!" in after["message"]:
            self.outcomes["doors_bashed_open"] += 1

    def use_tactical_item(self, hud, unseen, adjacent):
        can_read = not any(state in hud["rows"][-1] for state in ("Blind", "Confused"))
        antidote = next((name for name in ANTIDOTES if name in self.tactical_items), None)
        if self.poison_countdown >= 2 and antidote and (
            self.poison_countdown >= min(12, hud["hp"]) or self.poison_countdown >= 4 and hud["hp"] * 2 < hud["max_hp"]
        ):
            command = "E" if antidote in FOOD_ANTIDOTES else "q"
            item, reason, outcome = antidote, "treat_poison", "poison_remedies_used"
        elif self.game_turn < self.tactical_cooldown:
            return False
        elif unseen and not adjacent and not self.detect_invisible_countdown and "detect_potion" in self.tactical_items:
            command, item, reason, outcome = "q", "detect_potion", "quaff_detection", "detection_potions_used"
        elif can_read and unseen and not adjacent and "detect_scroll" in self.tactical_items:
            command, item, reason, outcome = "r", "detect_scroll", "read_detection", "detection_scrolls_used"
        else:
            return False
        self.apply_tactical(command, item, reason, outcome)
        return True

    def read_escape(self, hud, damage):
        if any(state in hud["rows"][-1] for state in ("Blind", "Confused")):
            return False
        item = next((name for name in ESCAPE_SCROLLS if name in self.tactical_items), None)
        if item is None:
            return False
        self.apply_tactical("r", item, "read_combat_escape", "combat_escape_scrolls_used")
        if self.pending_tactical:
            self.pending_escape = {
                "action": self.actions.total(), "item": item, "from_depth": self.depth,
                "from_position": self.floor.position, "hp_before": hud["hp"], "damage_last_three_turns": damage,
            }
        return True

    def throw_flask(self, hud):
        if "oil_flask" not in self.tactical_items or any(flag in hud["rows"][-1] for flag in ("Blind", "Confused")):
            return False
        target = visible_target(hud, min_distance=2, max_distance=6)
        if target is None:
            return False
        self.apply_tactical("t", "oil_flask", "throw_oil", "oil_flasks_thrown", direction=target[2])
        return True

    def apply_tactical(self, command, item, reason, outcome, direction=None):
        self.tactical_cooldown = self.game_turn + 3
        if self.press(command, f"{reason}_menu")["kind"] != "item_prompt":
            return
        after = self.press(chr(ord("a") + self.tactical_items[item]), reason)
        if direction is not None:
            if after["kind"] != "dir_prompt":
                raise RuntimeError(f"No direction prompt for {reason}")
            self.press(direction, f"aim_{reason}")
        self.pending_tactical = item, outcome, self.tactical_counts[item]
        self.gear_dirty = True

    def read_recall(self, hud, destination=None):
        if ("word_of_recall" not in self.tactical_items or self.recall_countdown
                or any(state in hud["rows"][-1] for state in ("Blind", "Confused"))):
            return False
        self.apply_tactical("r", "word_of_recall", "read_recall", "recall_scrolls_used")
        if self.pending_tactical:
            self.recall_travel_depth = destination
        return True

    def pray_if_useful(self, hud, threatened):
        if self.prayers.get("class") not in (2, 5) or any(flag in hud["rows"][-1] for flag in ("Blind", "Confused")):
            return False
        turn = self.game_turn
        target = visible_target(hud)
        in_combat = threatened or (target is not None and target[1] <= 4)
        if not in_combat and self.prayers["can_learn"] and turn - self.last_study_turn >= 12:
            self.last_study_turn = turn
            after = self.press("G", "learn_prayer")
            if after["message"].startswith("You have learned the prayer"):
                self.outcomes["prayers_learned"] += 1
                self.last_study_turn = turn - 12
                self.gear_dirty = True
                return True
        available = []
        if self.poison_countdown > 5:
            available.extend((16, 7))
        if in_combat and self.afraid_countdown:
            available.append(3)
        if hud["hp"] * 3 <= hud["max_hp"] * 2 and (threatened or self.poison_countdown):
            available.extend((27, 23, 18, 10))
            if threatened and hud["hp"] * 4 <= hud["max_hp"]:
                available.append(9)
            available.append(1)
        elif hud["hp"] < hud["max_hp"] and not in_combat and not self.prayers["worked"] & (1 << 1):
            available.append(1)
        if target is not None:
            ordinary, distance, _ = target
            if not ordinary and not self.heat_resistance_countdown:
                available.append(15)
            if not threatened and not self.bless_countdown and 2 <= distance <= 4:
                available.extend((11, 2))
            if not ordinary:
                available.append(28)
            if distance <= 8:
                available.append(17)
        if not threatened and self.safe_food == 0 and self.food_remaining < 7000:
            available.append(13)
        exit_kind = "up_stair" if self.resupply else "down_stair"
        if not threatened and len(self.floor.visits) >= 55 and exit_kind not in self.floor.terrain.values():
            available.append(6)
        if not in_combat:
            if self.depth and len(self.floor.visits) >= 8:
                available.extend(prayer for prayer in (4, 5) if not self.prayers["worked"] & (1 << prayer))
            if not self.bless_countdown and not self.prayers["worked"] & (1 << 2):
                available.append(2)
            if not self.prayers["worked"] & 1:
                available.append(0)
        for prayer in available:
            interval = 150 if prayer == 6 else 3
            if turn - self.last_prayer_turn.get(prayer, -1000) < interval:
                continue
            selection = prayer_selection(self.prayers, prayer, hud["level"] or 0, hud["mana"] or 0)
            if selection is None:
                continue
            self.last_prayer_turn[prayer] = turn
            book, line = selection
            screen = self.press("p", "prayer_menu")
            if screen["kind"] == "item_prompt":
                screen = self.press(chr(ord("a") + book), "choose_prayer_book")
            if screen["kind"] == "spell_list":
                letters = {}
                for row in screen["rows"][2:-2]:
                    entry = re.match(r"\s*([a-z])\)\s+(.*?)\s+\(mana \d+\)", row[SIDEBAR:])
                    if entry:
                        letters[entry[2]] = entry[1]
                name = PRAYERS[prayer][0]
                if letters and name not in letters:
                    raise RuntimeError(f"Prayer menu does not list {name!r} in the selected book")
                after = self.press(letters.get(name, chr(ord("a") + line)), "pray")
                if after["kind"] == "dir_prompt":
                    if prayer != 17 or target is None:
                        raise RuntimeError(f"Prayer {name!r} asked for an unexpected direction")
                    self.press(target[2], "aim_prayer")
                self.pending_prayer = {
                    "prayer": prayer, "turn": turn, "worked": self.prayers["worked"], "food": self.safe_food,
                    "poison": self.poison_countdown, "afraid": self.afraid_countdown, "bless": self.bless_countdown,
                    "heat": self.heat_resistance_countdown, "position": self.floor.position,
                }
            return True
        return False

    def run(self, limit):
        while True:
            hud = parse_screen(self.session.screen)
            if hud["kind"] in ("victory", "death"):
                won = (hud["kind"] == "victory" and "TOTAL WINNER" in hud["raw_text"]
                       and "has slain the Balrog and won the game." in hud["raw_text"])
                if won and self.pending_prayer:
                    self.outcomes["spell_cast_turns"] += 1
                    self.outcomes["spells_cast"] += 1
                    self.prayer_results[PRAYERS[self.pending_prayer["prayer"]][0]] += 1
                clean_exit, _, details = exit_from_end_screen(self.session)
                outcome = "victory" if won else "death" if hud["kind"] == "death" else "unexpected"
                return outcome, {
                    "clean_exit": clean_exit, "exit_details": details, "final_screen": hud["raw_text"],
                }
            if hud["kind"] == "title":
                self.press("\n", "start")
                continue
            if "[ESC to leave]" in hud["footer"]:
                self.shop(hud)
                continue
            if (hud["kind"] != "playing" or hud["player"] is None or hud["depth"] is None
                    or hud["hp"] is None or hud["max_hp"] is None):
                raise RuntimeError(f"Unexpected screen {hud['kind']!r}: {hud['message']!r}")
            self.observe(hud)
            at_limit = self.actions.total() >= limit
            if (self.depth or self.gear_dirty or self.pending_prayer or self.last_sample_visit != self.visit or at_limit
                    or self.actions.total() - self.last_sample_action >= self.sample_every):
                self.sample(hud)
            if at_limit:
                clean_exit, _, details = quit_from_playing_and_verify(self.session)
                return "action_limit", {
                    "clean_exit": clean_exit, "exit_details": details, "final_screen": hud["raw_text"],
                }
            self.step(hud)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--gen", choices=("classic", "cavern"), default="classic")
    parser.add_argument("--race", type=int, choices=range(8), default=7)
    parser.add_argument("--class", dest="class_id", type=int, choices=range(6), default=0)
    parser.add_argument("--basic-loadout", action="store_true", help="buy only initial food and light for comparison")
    parser.add_argument("--recall-kit", action="store_true", help="prioritize Recall over starting equipment")
    parser.add_argument("--provision-recall", action="store_true", help="keep a spare Recall scroll for the next return to town")
    parser.add_argument("--train", action="store_true", help="delay risky descents and keep a larger return food reserve")
    parser.add_argument("--throw-oil", action="store_true", help="buy oil and throw it at visible dungeon enemies")
    parser.add_argument("--poison-kit", action="store_true", help="shop for antidotes before armor")
    parser.add_argument("--escape-kit", action="store_true", help="shop for escape scrolls before weapons and armor")
    parser.add_argument("--retreat-to-stairs", action="store_true", help="prioritize upstairs escape and recovery during deep fights")
    parser.add_argument("--max-actions", type=int, default=3000)
    parser.add_argument("--action-log", type=Path, help="write one JSON line per confirmed bot action")
    parser.add_argument("--sample-every", type=int, default=25, help="actions between progress samples in town")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.max_actions < 1 or args.sample_every < 1:
        parser.error("--max-actions and --sample-every must be positive")

    binary = args.binary.resolve()
    root = binary.parent if (binary.parent / "assets").exists() else PROJECT_ROOT
    with tempfile.TemporaryDirectory(prefix="umoria-campaign-") as temp:
        save_path = Path(temp) / "save.txt"
        session = TuiSession(binary, [
            "--mode", "tui", "--controls", "vi", "--seed", args.seed, "--gen", args.gen,
            "--race", args.race, "--class", args.class_id, "--name", "Campaign Bot",
            "--save", save_path,
        ], root)
        campaign = Campaign(session, args.seed, save_path, args.sample_every, basic_loadout=args.basic_loadout,
                            train=args.train, recall_kit=args.recall_kit, throw_oil=args.throw_oil,
                            poison_kit=args.poison_kit, escape_kit=args.escape_kit, retreat_to_stairs=args.retreat_to_stairs,
                            provision_recall=args.provision_recall)
        if args.action_log:
            campaign.action_log = args.action_log.open("w", encoding="utf-8")
        try:
            status, details = campaign.run(args.max_actions)
        except RuntimeError as err:
            status = "error"
            details = {"error": str(err), "final_screen": session.screen.render_text()}
        finally:
            session.close()
            if campaign.action_log is not None:
                campaign.action_log.close()

    report = {
        "status": status, "binary": str(binary), "seed": args.seed, "generator": args.gen,
        "race": args.race, "class": args.class_id,
        "basic_loadout": args.basic_loadout,
        "recall_kit": args.recall_kit,
        "provision_recall": args.provision_recall,
        "training_policy": args.train,
        "throw_oil_policy": args.throw_oil,
        "poison_kit": args.poison_kit,
        "escape_kit": args.escape_kit,
        "retreat_to_stairs": args.retreat_to_stairs,
        **campaign.progress(status == "victory"), **details,
    }
    output = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0 if status == "victory" and details["clean_exit"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
