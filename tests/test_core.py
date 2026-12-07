"""
Core logic tests for the Clothes Management System.
Run:  python -m unittest discover tests -v
"""
import os
import sys
import tempfile
import datetime
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import DBManager, verify_password  # noqa: E402
import reports  # noqa: E402


class BaseTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.path)
        self.db = DBManager(self.path)

    def tearDown(self):
        if os.path.exists(self.path):
            os.remove(self.path)


class TestUsers(BaseTest):
    def test_first_run_has_no_admin(self):
        self.assertFalse(self.db.admin_exists())

    def test_register_and_login(self):
        self.db.register_user("owner", "secret1", "admin", confirm="secret1")
        self.assertTrue(self.db.admin_exists())
        self.assertEqual(self.db.authenticate("owner", "secret1"), "admin")
        self.assertIsNone(self.db.authenticate("owner", "wrong"))

    def test_password_is_hashed(self):
        self.db.register_user("u1", "pass1", "staff")
        stored = self.db._conn().execute("SELECT password FROM users WHERE username='u1'").fetchone()[0]
        self.assertNotEqual(stored, "pass1")
        self.assertTrue(verify_password("pass1", stored))

    def test_register_validation(self):
        with self.assertRaises(ValueError):
            self.db.register_user("", "pass1", "staff")
        with self.assertRaises(ValueError):
            self.db.register_user("x", "pass1", "staff", confirm="other")
        self.db.register_user("x", "pass1", "staff")
        with self.assertRaises(ValueError):
            self.db.register_user("x", "pass2", "staff")

    def test_cannot_delete_self_or_last_admin(self):
        self.db.register_user("a1", "pass1", "admin")
        self.db.register_user("s1", "pass1", "staff")
        a1 = [u["id"] for u in self.db.list_users() if u["username"] == "a1"][0]
        with self.assertRaises(ValueError):
            self.db.delete_user(a1, "a1")      # self
        with self.assertRaises(ValueError):
            self.db.delete_user(a1, "s1")      # last admin


class TestItemsAndSearch(BaseTest):
    def setUp(self):
        super().setUp()
        self.shirt = self.db.add_item("Formal Shirt", "Men", "Summer", 800, 1500, 10)
        self.jacket = self.db.add_item("Puffer Jacket", "Kids", "Winter", 1200, 2500, 3)
        self.kurti = self.db.add_item("Lawn Kurti", "Women", "Summer", 1000, 1800, 0)

    def test_opening_stock_recorded_as_purchase(self):
        s, e = datetime.date.today(), datetime.date.today()
        data = self.db.report_data(s, e)
        self.assertEqual(data["purchased_qty"], 13)
        self.assertEqual(data["stock_qty"], 13)

    def test_search_by_name_id_category_season(self):
        self.assertEqual([r["id"] for r in self.db.search_items("shirt", "Name")], [self.shirt])
        self.assertEqual([r["id"] for r in self.db.search_items(str(self.jacket), "ID")], [self.jacket])
        self.assertEqual([r["id"] for r in self.db.search_items(category="Women")], [self.kurti])
        self.assertEqual(sorted(r["id"] for r in self.db.search_items(season="Summer")), sorted([self.shirt, self.kurti]))
        self.assertEqual([r["id"] for r in self.db.search_items("winter", "Any")], [self.jacket])
        self.assertEqual([r["id"] for r in self.db.search_items(category="Men", season="Winter")], [])
        self.assertNotIn(self.kurti, [r["id"] for r in self.db.search_items(in_stock_only=True)])
        self.assertEqual(sorted(r["id"] for r in self.db.search_items(low_stock_only=True)), sorted([self.jacket, self.kurti]))

    def test_invalid_item_rejected(self):
        with self.assertRaises(ValueError):
            self.db.add_item("", "Men", "Summer", 1, 2)
        with self.assertRaises(ValueError):
            self.db.add_item("X", "Aliens", "Summer", 1, 2)
        with self.assertRaises(ValueError):
            self.db.add_item("X", "Men", "Summer", -5, 2)

    def test_update_does_not_change_stock(self):
        self.db.update_item(self.shirt, "Formal Shirt XL", "Men", "Summer", 850, 1600)
        it = self.db.get_item(self.shirt)
        self.assertEqual((it["name"], it["stock"], it["sale_price"]), ("Formal Shirt XL", 10, 1600))

    def test_soft_delete_keeps_history(self):
        self.db.create_sale([(self.shirt, 2)])
        self.db.deactivate_item(self.shirt)
        self.assertNotIn(self.shirt, [r["id"] for r in self.db.search_items()])
        today = datetime.date.today()
        data = self.db.report_data(today, today)
        self.assertEqual(data["sold_items"][0]["name"], "Formal Shirt")


class TestSalesPurchases(BaseTest):
    def setUp(self):
        super().setUp()
        self.shirt = self.db.add_item("Formal Shirt", "Men", "Summer", 800, 1500, 10)
        self.jacket = self.db.add_item("Puffer Jacket", "Kids", "Winter", 1200, 2500, 3)

    def test_sale_deducts_stock_and_calculates_profit(self):
        r = self.db.create_sale([(self.shirt, 2), (self.shirt, 1)], "staff")
        self.assertEqual(self.db.get_item(self.shirt)["stock"], 7)
        self.assertEqual(r["grand_total"], 4500)
        self.assertEqual(r["profit"], (1500 - 800) * 3)

    def test_oversell_rolls_back_whole_sale(self):
        with self.assertRaises(ValueError):
            self.db.create_sale([(self.shirt, 2), (self.jacket, 4)])
        self.assertEqual(self.db.get_item(self.shirt)["stock"], 10)
        self.assertEqual(self.db.get_item(self.jacket)["stock"], 3)
        today = datetime.date.today()
        self.assertEqual(self.db.report_data(today, today)["transactions"], 0)

    def test_purchase_adds_stock_with_stored_price(self):
        total = self.db.add_purchase(self.jacket, 5)
        self.assertEqual(total, 5 * 1200)
        self.assertEqual(self.db.get_item(self.jacket)["stock"], 8)
        with self.assertRaises(ValueError):
            self.db.add_purchase(self.jacket, 0)

    def test_profit_uses_cost_at_time_of_sale(self):
        self.db.create_sale([(self.shirt, 1)])
        self.db.update_item(self.shirt, "Formal Shirt", "Men", "Summer", 1000, 1500)
        self.db.create_sale([(self.shirt, 1)])
        today = datetime.date.today()
        self.assertEqual(self.db.report_data(today, today)["profit"], 700 + 500)


class TestReports(BaseTest):
    def test_period_ranges(self):
        d = datetime.date
        self.assertEqual(reports.period_range("Daily", 2024, 2, 29), (d(2024, 2, 29), d(2024, 2, 29)))
        self.assertEqual(reports.period_range("Weekly", 2024, 2, 29), (d(2024, 2, 26), d(2024, 3, 3)))
        self.assertEqual(reports.period_range("Monthly", 2024, 2), (d(2024, 2, 1), d(2024, 2, 29)))
        self.assertEqual(reports.period_range("Monthly", 2023, 2), (d(2023, 2, 1), d(2023, 2, 28)))
        self.assertEqual(reports.period_range("Yearly", 2025), (d(2025, 1, 1), d(2025, 12, 31)))
        self.assertEqual(reports.period_range("Daily", 2023, 2, 31)[0], d(2023, 2, 28))  # clamped
        with self.assertRaises(ValueError):
            reports.period_range("Custom", 2025, custom_start=d(2025, 5, 2), custom_end=d(2025, 5, 1))

    def test_report_totals_and_text(self):
        shirt = self.db.add_item("Formal Shirt", "Men", "Summer", 800, 1500, 10)
        self.db.create_sale([(shirt, 4)])
        self.db.add_purchase(shirt, 6)
        today = datetime.date.today()
        data = self.db.report_data(today, today)
        self.assertEqual(data["sold_qty"], 4)
        self.assertEqual(data["revenue"], 6000)
        self.assertEqual(data["profit"], 2800)
        self.assertEqual(data["purchased_qty"], 16)
        self.assertEqual(data["stock_qty"], 12)
        text = reports.build_report(data, "Daily", today, today, "All", self.db.get_shop_info(), "admin")
        for word in ("STOCK REPORT", "SALES REPORT", "PURCHASE REPORT", "PROFIT REPORT", "Formal Shirt"):
            self.assertIn(word, text)
        only_profit = reports.build_report(data, "Daily", today, today, "Profit", self.db.get_shop_info())
        self.assertNotIn("PURCHASE REPORT", only_profit)

    def test_export_txt(self):
        today = datetime.date.today()
        path = reports.export_txt("hello", "Daily", today)
        self.assertTrue(os.path.exists(path))
        os.remove(path)


class TestMigration(unittest.TestCase):
    def test_legacy_database_is_upgraded(self):
        import sqlite3
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT)")
        c.execute("CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, season TEXT, purchase_price REAL, sale_price REAL, stock INTEGER)")
        c.execute("CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, receipt_id TEXT, item_id INTEGER, quantity INTEGER, sale_price REAL, profit REAL, total REAL, date TEXT)")
        c.execute("CREATE TABLE purchases (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, quantity INTEGER, purchase_price REAL, date TEXT)")
        c.execute("INSERT INTO users (username,password,role) VALUES ('admin','admin123','admin')")
        c.execute("INSERT INTO items (name,category,season,purchase_price,sale_price,stock) VALUES ('Old','Men','All',10,20,5)")
        c.commit(); c.close()
        db = DBManager(path)
        self.assertEqual(db.authenticate("admin", "admin123"), "admin")
        self.assertEqual(db.get_item(1)["season"], "All Season")
        self.assertEqual(len(db.search_items()), 1)
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
