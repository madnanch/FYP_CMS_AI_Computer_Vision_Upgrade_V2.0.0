"""
GUI & UI/UX tests: verifies every screen renders cleanly with zero overflow at
minsize (1100x700) in BOTH Light and Dark mode, plus interactive widgets
(filter chips, cash/change calculator, clickable calendar, report KPIs,
sort indicators, button hover colors, POS quick-add/nudge, role guards).
Run:  python -m unittest tests.test_gui -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402
from config import COLOR_SUCCESS, COLOR_SUCCESS_HOVER, set_theme, get_theme  # noqa: E402
from components import ModernButton, _sort_tree  # noqa: E402
from database import DBManager  # noqa: E402


class TestGui(unittest.TestCase):
    def setUp(self):
        set_theme("light")
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.path)
        self.orig_db = main.DBManager
        main.DBManager = lambda: DBManager(self.path)
        self.app = main.ClothesApp()
        self.app.withdraw()
        self.app.geometry("1100x700")
        self.app.update_idletasks()
        self.app.db.register_user("owner", "pass1", "admin")
        self.app.db.register_user("cashier", "pass1", "staff")
        self.shirt_id = self.app.db.add_item("Formal Shirt", "Men", "Summer", 800, 1500, 10)
        self.jacket_id = self.app.db.add_item("Kids Jacket", "Kids", "Winter", 1200, 2500, 3)

    def tearDown(self):
        self.app.destroy()
        set_theme("light")
        main.DBManager = self.orig_db
        if os.path.exists(self.path):
            os.remove(self.path)

    def test_all_pages_render_without_overflow_in_light_and_dark_mode(self):
        self.app.show_login()
        self.app.update_idletasks()
        self.app.show_register(first_run=False)
        self.app.update_idletasks()

        for mode in ("light", "dark"):
            set_theme(mode)
            self.app.apply_ttk_theme()
            for user, role in (("owner", "admin"), ("cashier", "staff")):
                self.app.user, self.app.role = user, role
                self.app.load_dashboard()
                self.app.update_idletasks()
                for page in main.PAGES:
                    if self.app.can_access(page):
                        self.app.nav(page)
                        self.app.update_idletasks()
                        cw = self.app.content.winfo_width()
                        ch = self.app.content.winfo_height()
                        reqw = self.app.content.winfo_reqwidth()
                        reqh = self.app.content.winfo_reqheight()
                        self.assertLessEqual(reqw, cw, f"{page} ({mode}) overflows X ({reqw} > {cw})")
                        self.assertLessEqual(reqh, ch, f"{page} ({mode}) overflows Y ({reqh} > {ch})")
                self.assertFalse(self.app.can_access("set") and role == "staff")

    def test_theme_toggle_preserves_active_page(self):
        self.app.user, self.app.role = "owner", "admin"
        self.app.load_dashboard()
        self.app.nav("rep")
        self.assertEqual(get_theme(), "light")
        self.app.toggle_theme()
        self.assertEqual(get_theme(), "dark")
        self.assertEqual(self.app.active_page, "rep")

    def test_modern_button_hover_matches_color(self):
        btn = ModernButton(self.app, text="Save", bg=COLOR_SUCCESS)
        self.assertEqual(btn._hover, COLOR_SUCCESS_HOVER)

    def test_inventory_search_reset_sort_and_low_stock_nav(self):
        self.app.user, self.app.role = "owner", "admin"
        self.app.load_dashboard()
        self.app.nav("inv", low_stock_only=True)
        self.app.update_idletasks()
        inv = self.app.content.winfo_children()[-1].winfo_children()[0]
        self.assertEqual(len(inv.tree.get_children()), 1)
        inv.search.reset()
        self.assertEqual(len(inv.tree.get_children()), 2)
        _sort_tree(inv.tree, "Name")
        self.assertIn("▲", inv.tree.heading("Name", "text"))
        _sort_tree(inv.tree, "Name")
        self.assertIn("▼", inv.tree.heading("Name", "text"))

    def test_pos_chips_quick_add_nudge_and_change_calc(self):
        self.app.user, self.app.role = "owner", "admin"
        self.app.load_dashboard()
        self.app.nav("sales")
        self.app.update_idletasks()
        sales = self.app.content.winfo_children()[-1].winfo_children()[0]

        # Filter chips
        sales.select_category("Kids")
        self.assertEqual(len(sales.tree.get_children()), 1)
        sales.select_category("All")
        self.assertEqual(len(sales.tree.get_children()), 2)

        # Quick add + nudge
        first = sales.tree.get_children()[0]
        sales.tree.selection_set(first)
        sales.quick_add(1)
        sales.quick_add(1)
        self.assertEqual(len(sales.cart), 1)
        cart_line = sales.cart_tree.get_children()[0]
        sales.cart_tree.selection_set(cart_line)
        sales.nudge_qty(-1)
        self.assertEqual(list(sales.cart.values())[0]["qty"], 1)

        # Cash / change calculator
        sales.cash_var.set("3000")
        self.assertIn("Change:", sales.change_lbl.cget("text"))
        sales.cash_var.set("100")
        self.assertIn("Short:", sales.change_lbl.cget("text"))

    def test_reports_clickable_calendar_and_kpis(self):
        self.app.db.create_sale([(self.shirt_id, 2)], "owner")
        self.app.user, self.app.role = "owner", "admin"
        self.app.load_dashboard()
        self.app.nav("rep")
        self.app.update_idletasks()
        rep = self.app.content.winfo_children()[-1].winfo_children()[0]
        self.assertIn("3,000", rep.kpi_vals["revenue"].cget("text"))
        self.assertEqual(rep.kpi_vals["sold"].cget("text"), "2")

        # Click a past date via calendar callback
        rep._on_cal_pick(2024, 2, 15)
        self.assertEqual(rep.year.get(), "2024")
        self.assertEqual(rep.month.get(), "February")
        self.assertEqual(rep.day.get(), "15")

        rep.section.set("Profit")
        rep.generate()
        self.assertNotIn("STOCK REPORT", rep.report_text)
        self.assertIn("PROFIT REPORT", rep.report_text)


if __name__ == "__main__":
    unittest.main()
