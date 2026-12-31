"""Campaign policy tests with synthetic terminal observations."""
import unittest
from unittest.mock import Mock

from campaign_bot import Campaign, MAP_COLS, MAP_ROWS, SIDEBAR, TRAVEL_FOOD


class InventoryFoodTest(unittest.TestCase):
    def eat_from(self, *items):
        bot = Campaign(Mock(), 1, None, 1)
        rows = [" " * SIDEBAR + item for item in items]
        bot.press = Mock(side_effect=[
            {"kind": "inventory", "rows": rows}, {}, {"kind": "item_prompt"},
            {"kind": "playing", "message": "That tasted good."},
        ])
        bot.eat()
        return bot.press

    def test_skip_potion_before_rations(self):
        press = self.eat_from("j) Slime Mold Juice", "k) 5 Rations of Food")
        press.assert_called_with("k", "eat")

    def test_juice_alone_does_not_open_eat_prompt(self):
        press = self.eat_from("b) 2 Slime Mold Juice")
        self.assertEqual(press.call_count, 2)
        press.assert_called_with("\x1b", "close_inventory")

    def test_real_molds_are_edible(self):
        for label in ("Slime Mold", "2 Slime Molds"):
            with self.subTest(label=label):
                self.eat_from("b) " + label).assert_called_with("b", "eat")


class RationTheftTest(unittest.TestCase):
    def setUp(self):
        bot = self.bot = Campaign(Mock(), 1, None, 1)
        bot.depth = 6
        bot.game_turn = 50
        bot.last_ration_theft = 49
        bot.food_remaining = 3018
        bot.safe_food = 1
        bot.travel_food = True
        bot.floor.position = (10, 10)
        bot.eat = Mock()
        bot.move_route = Mock()
        bot.press = Mock(return_value={"kind": "playing"})
        grid = [[(".", None)] * MAP_COLS for _ in range(MAP_ROWS)]
        grid[10][10] = ("@", None)
        self.hud = dict(kind="playing", player=(10, 10), map=grid, rows=[""],
                        message="", hp=30, max_hp=30, level=6, gold=384,
                        mana=0, max_mana=0)

    def test_protect_last_ration_after_disengaging(self):
        self.bot.step(self.hud)
        self.bot.eat.assert_called_once_with(TRAVEL_FOOD)

    def test_no_meal_in_contact(self):
        self.hud["map"][10][11] = ("o", (110, 220, 110))
        self.bot.step(self.hud)
        self.bot.eat.assert_not_called()

    def test_no_early_meal_without_recent_theft(self):
        self.bot.last_ration_theft = 20
        self.bot.step(self.hud)
        self.bot.eat.assert_not_called()

    def test_keep_spares(self):
        self.bot.safe_food = 2
        self.bot.step(self.hud)
        self.bot.eat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
