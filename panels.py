# FILE: panels.py
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import calendar
import datetime

from config import *
from components import (ModernButton, PasswordEntry, FilterChip, IconBadge, DonutChart,
                        create_card_frame, field_label, styled_entry, readonly_combo,
                        make_tree, fill_tree, center_dialog)
import reports


def fmt(v):
    return "{:,.0f}".format(v or 0)


def header(parent, title, subtitle=None):
    h = tk.Frame(parent, bg=T["surface"])
    h.pack(fill="x", pady=(0, 10))
    tk.Label(h, text=title, font=(FONT_FAMILY, 16, "bold"), fg=T["text"], bg=T["surface"]).pack(side="left")
    if subtitle:
        tk.Label(h, text=subtitle, font=FONT_SMALL, fg=T["text_sec"], bg=T["surface"]).pack(side="left", padx=12, pady=(4, 0))
    return h


# ---------------------------------------------------------------- SEARCH BAR
class SearchBar(tk.Frame):
    """Search by Name / ID / Any attribute + Category + Season filters, with Clear button."""
    def __init__(self, parent, on_change, show_low_stock=False, compact=False,
                 initial_low_stock=False, show_dropdowns=True):
        super().__init__(parent, bg=T["surface_alt"], padx=8, pady=7)
        self.on_change = on_change
        self._suspend = False
        self._show_dropdowns = show_dropdowns
        self._cat_val = "All"
        self._sea_val = "All"

        row1 = tk.Frame(self, bg=T["surface_alt"])
        row1.pack(fill="x")

        tk.Label(row1, text="🔍", bg=T["surface_alt"], fg=T["text_sec"], font=FONT_NORMAL).pack(side="left")
        self.text = tk.StringVar()
        e = tk.Entry(row1, textvariable=self.text, font=FONT_NORMAL, bg=T["input_bg"], fg=T["text"],
                     insertbackground=T["text"], relief="flat", highlightthickness=1,
                     highlightbackground=T["input_border"], highlightcolor=COLOR_ACCENT)
        e.pack(side="left", fill="x", expand=True, padx=(6, 6), ipady=3)
        self.text.trace_add("write", lambda *a: self._trigger())
        self.entry = e

        clear_btn = tk.Button(row1, text="✕ Clear", font=(FONT_FAMILY, 8, "bold"), bg=T["chip_bg"],
                              fg=T["chip_fg"], relief="flat", bd=0, padx=8, pady=3, cursor="hand2",
                              activebackground=T["chip_hover"], activeforeground=T["text"], command=self.reset)
        clear_btn.pack(side="right", padx=(4, 0))

        self.field = None
        self.category = None
        self.season = None
        if show_dropdowns:
            filters = tk.Frame(self, bg=T["surface_alt"]) if compact else row1
            if compact:
                filters.pack(fill="x", pady=(6, 0))
            self.field = self._combo(filters, "By", ["Any", "Name", "ID"], 5)
            self.category = self._combo(filters, "Category", ["All"] + CATEGORIES, 7)
            self.season = self._combo(filters, "Season", ["All"] + SEASONS, 9)
        else:
            self.field = self._combo(row1, "By", ["Any", "Name", "ID"], 5)

        self.low = tk.BooleanVar(value=bool(initial_low_stock))
        if show_low_stock and show_dropdowns:
            tk.Checkbutton(filters, text="Low stock", variable=self.low, bg=T["surface_alt"],
                           fg=T["text"], selectcolor=T["input_bg"], activebackground=T["surface_alt"],
                           activeforeground=T["text"], font=FONT_SMALL, command=self._trigger).pack(side="left", padx=(6, 0))

    def _combo(self, parent, label, values, width):
        tk.Label(parent, text=label, bg=T["surface_alt"], fg=T["text_sec"], font=FONT_SMALL_BOLD).pack(side="left", padx=(6, 3))
        cb = readonly_combo(parent, values, width=width)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._trigger())
        return cb

    def _trigger(self):
        if not self._suspend:
            self.on_change()

    def set_category(self, val):
        self._cat_val = val
        if self.category:
            self.category.set(val)

    def set_season(self, val):
        self._sea_val = val
        if self.season:
            self.season.set(val)

    def reset(self):
        self._suspend = True
        self.text.set("")
        if self.field:
            self.field.set("Any")
        self._cat_val = "All"
        self._sea_val = "All"
        if self.category:
            self.category.set("All")
        if self.season:
            self.season.set("All")
        self.low.set(False)
        self._suspend = False
        self.on_change()
        self.entry.focus_set()

    def params(self):
        return dict(
            text=self.text.get(),
            field=self.field.get() if self.field else "Any",
            category=self.category.get() if self.category else self._cat_val,
            season=self.season.get() if self.season else self._sea_val,
            low_stock_only=self.low.get(),
        )


# =============================================================== 1. DASHBOARD
class DashboardPanel(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        db = app.db
        stats = db.dashboard_stats()

        # Header: greeting on left, date cleanly right-aligned
        head = tk.Frame(self, bg=T["bg"])
        head.pack(fill="x", pady=(0, 14))
        hour = datetime.datetime.now().hour
        greeting = "Good Morning" if hour < 12 else ("Good Afternoon" if hour < 17 else "Good Evening")
        tk.Label(head, text="{}, {}!".format(greeting, app.user.title()), font=(FONT_FAMILY, 20, "bold"),
                 bg=T["bg"], fg=T["text"]).pack(side="left")
        tk.Label(head, text=datetime.date.today().strftime("%A, %d %B %Y"),
                 font=FONT_NORMAL, bg=T["bg"], fg=T["text_sec"]).pack(side="right", pady=(6, 0))

        # KPI stat cards with tinted IconBadges
        cards = tk.Frame(self, bg=T["bg"])
        cards.pack(fill="x", pady=(0, 14))
        card_defs = [
            ("Total Stock", "{:,} items".format(stats["stock"]), "📦", COLOR_ACCENT, T["tint_teal"],
             (lambda: app.nav("inv")) if app.can_access("inv") else None),
            ("Today's Revenue", "{} {}".format(CURRENCY, fmt(stats["revenue"])), "💰", COLOR_SUCCESS, T["tint_green"], None),
        ]
        if app.role == "admin":
            card_defs.append(("Today's Profit", "{} {}".format(CURRENCY, fmt(stats["profit"])), "📈", COLOR_PURPLE, T["tint_purple"],
                              lambda: app.nav("rep")))
        card_defs.append(("Low Stock Alerts", "{} items".format(stats["low_stock"]), "⚠", COLOR_DANGER, T["tint_red"],
                          (lambda: app.nav("inv", low_stock_only=True)) if app.can_access("inv") else None))

        for i, (title, val, icon, color, tint, on_click) in enumerate(card_defs):
            cards.columnconfigure(i, weight=1, uniform="stat")
            pad = (0, 0) if i == len(card_defs) - 1 else (0, 12)
            self.stat_card(cards, title, val, icon, color, tint, i, pad, on_click)

        # Lower section: interactive 7-day sales chart (left) + Donut & Recent Sales (right)
        lower = tk.Frame(self, bg=T["bg"])
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=2, minsize=280)
        lower.rowconfigure(0, weight=1)

        # --- Interactive 7-day sales chart with hover tooltips ---
        chart_card = create_card_frame(lower, padding=16)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        ch = tk.Frame(chart_card, bg=T["surface"])
        ch.pack(fill="x", pady=(0, 8))
        tk.Label(ch, text="Sales — Last 7 Days", font=FONT_TITLE, bg=T["surface"], fg=T["text"]).pack(side="left")
        self.chart_hint = tk.Label(ch, text="Hover over a bar for details", font=(FONT_FAMILY, 8),
                                   bg=T["surface"], fg=T["text_sec"])
        self.chart_hint.pack(side="right")

        self.canvas = tk.Canvas(chart_card, bg=T["surface_alt"], height=180, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.sales_data = db.daily_sales_detail(7)
        self._bars = []  # [(x0, x1, date, rev, cnt)]
        self._hovered_idx = None
        self.canvas.bind("<Configure>", lambda e: self.draw_chart())
        self.canvas.bind("<Motion>", self._on_chart_hover)
        self.canvas.bind("<Leave>", self._on_chart_leave)

        # --- Right column: insights ---
        right = tk.Frame(lower, bg=T["bg"])
        right.grid(row=0, column=1, sticky="nsew")

        # 1. Conditional Low Stock alert strip
        low_items = db.search_items(low_stock_only=True)
        if low_items:
            low_card = create_card_frame(right, padding=12)
            low_card.pack(fill="x", pady=(0, 12))
            lh = tk.Frame(low_card, bg=T["surface"])
            lh.pack(fill="x", pady=(0, 4))
            tk.Label(lh, text="⚠ Low Stock (≤ {})".format(LOW_STOCK_LIMIT), font=FONT_BOLD, bg=T["surface"],
                     fg=COLOR_DANGER).pack(side="left")
            if app.can_access("inv"):
                view_all = tk.Label(lh, text="View →", font=FONT_SMALL_BOLD, fg=COLOR_ACCENT, bg=T["surface"], cursor="hand2")
                view_all.pack(side="right")
                view_all.bind("<Button-1>", lambda e: app.nav("inv", low_stock_only=True))
            for it in low_items[:3]:
                lbl = tk.Label(low_card, text="#{}  {} — {} left".format(it["id"], it["name"][:24], it["stock"]),
                               bg=T["surface"], fg=T["text"], font=FONT_SMALL, anchor="w",
                               cursor="hand2" if app.can_access("inv") else "")
                lbl.pack(fill="x", pady=1)
                if app.can_access("inv"):
                    lbl.bind("<Button-1>", lambda e: app.nav("inv", low_stock_only=True))

        # 2. Stock by Category Donut Chart
        cat_card = create_card_frame(right, padding=14)
        cat_card.pack(fill="x", pady=(0, 12))
        tk.Label(cat_card, text="Stock by Category", font=FONT_TITLE, bg=T["surface"], fg=T["text"]).pack(anchor="w", pady=(0, 8))
        cat_rows = db.stock_by_category()
        donut_items = [(r["category"], r["qty"], "{} prod".format(r["products"])) for r in cat_rows]
        self.donut = DonutChart(cat_card, donut_items, [COLOR_ACCENT, COLOR_PURPLE, COLOR_SUCCESS], center_label="Items")
        self.donut.pack(fill="x")

        # 3. Recent Sales
        rec_card = create_card_frame(right, padding=14)
        rec_card.pack(fill="both", expand=True)
        rh = tk.Frame(rec_card, bg=T["surface"])
        rh.pack(fill="x", pady=(0, 6))
        tk.Label(rh, text="Recent Sales", font=FONT_TITLE, bg=T["surface"], fg=T["text"]).pack(side="left")
        if app.can_access("rep"):
            rep_lnk = tk.Label(rh, text="Reports →", font=FONT_SMALL_BOLD, fg=COLOR_ACCENT, bg=T["surface"], cursor="hand2")
            rep_lnk.pack(side="right")
            rep_lnk.bind("<Button-1>", lambda e: app.nav("rep"))

        recent = db.recent_sales(5)
        if not recent:
            tk.Label(rec_card, text="No sales recorded yet.", bg=T["surface"], fg=T["text_sec"], font=FONT_SMALL).pack(anchor="w")
        for s in recent:
            rline = tk.Frame(rec_card, bg=T["surface"])
            rline.pack(fill="x", pady=2)
            dt_short = (s["date"] or "")[:10]
            tk.Label(rline, text="#{}  •  {} ({} qty)".format(str(s["receipt_id"])[-6:], dt_short, s["qty"]),
                     font=FONT_SMALL, bg=T["surface"], fg=T["text"]).pack(side="left")
            tk.Label(rline, text="{} {}".format(CURRENCY, fmt(s["total"])),
                     font=FONT_SMALL_BOLD, bg=T["surface"], fg=COLOR_SUCCESS).pack(side="right")

    def draw_chart(self):
        c = self.canvas
        c.delete("all")
        self._bars = []
        w, h = c.winfo_width(), c.winfo_height()
        if w < 80 or h < 80:
            return
        pad_l, pad_r, pad_b, pad_t = 52, 20, 32, 26
        values = [rev for _, rev, _ in self.sales_data]
        top = max(values) or 1000
        n = len(values)
        plot_w = w - pad_l - pad_r
        plot_h = h - pad_b - pad_t
        slot = plot_w / n
        bar_w = min(46, slot * 0.56)
        today = datetime.date.today()

        # Horizontal gridlines & Y-axis labels (0%, 50%, 100%)
        for frac in (0.0, 0.5, 1.0):
            y = h - pad_b - plot_h * frac
            c.create_line(pad_l, y, w - pad_r, y, fill=T["grid_line"], width=1, dash=(2, 3) if frac > 0 else ())
            lbl_val = fmt(top * frac) if any(values) else ("0" if frac == 0 else "")
            if lbl_val:
                c.create_text(pad_l - 8, y, text=lbl_val, anchor="e", font=(FONT_FAMILY, 8), fill=T["text_sec"])

        for i, (d, v, cnt) in enumerate(self.sales_data):
            x0 = pad_l + i * slot + (slot - bar_w) / 2
            x1 = x0 + bar_w
            self._bars.append((x0 - 6, x1 + 6, d, v, cnt))
            is_hov = (self._hovered_idx == i)
            if v > 0:
                bar_h = max(6, plot_h * (v / top))
                y0 = h - pad_b - bar_h
                y1 = h - pad_b
                if is_hov:
                    color = COLOR_ACCENT_HOVER
                else:
                    color = COLOR_ACCENT if d == today else "#64748b"
                # Rounded top bar
                r = min(6, bar_w / 3, bar_h / 2)
                c.create_oval(x0, y0, x0 + 2 * r, y0 + 2 * r, fill=color, outline="")
                c.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=color, outline="")
                c.create_rectangle(x0 + r, y0, x1 - r, y0 + r, fill=color, outline="")
                c.create_rectangle(x0, y0 + r, x1, y1, fill=color, outline="")
                c.create_text((x0 + x1) / 2, y0 - 10, text=fmt(v), font=(FONT_FAMILY, 8, "bold"), fill=T["text"])
            c.create_text((x0 + x1) / 2, h - pad_b + 14, text="{} {}".format(calendar.day_abbr[d.weekday()], d.day),
                          font=(FONT_FAMILY, 8, "bold" if (d == today or is_hov) else "normal"),
                          fill=COLOR_ACCENT if (d == today or is_hov) else T["text_sec"])

        if not any(values):
            c.create_text(pad_l + plot_w / 2, pad_t + plot_h / 2, text="No sales recorded in the last 7 days",
                          fill=T["text_sec"], font=FONT_NORMAL)

        # Hover tooltip overlay
        if self._hovered_idx is not None and 0 <= self._hovered_idx < len(self._bars):
            bx0, bx1, d, v, cnt = self._bars[self._hovered_idx]
            tip = "{} {} • {} {} ({} order{})".format(
                calendar.day_abbr[d.weekday()], d.strftime("%d %b"),
                CURRENCY, fmt(v), cnt, "" if cnt == 1 else "s")
            cx = max(pad_l + 95, min(w - pad_r - 95, (bx0 + bx1) / 2))
            c.create_rectangle(cx - 98, 4, cx + 98, 24, fill=T["sidebar"], outline="")
            c.create_text(cx, 14, text=tip, fill=COLOR_WHITE, font=(FONT_FAMILY, 8, "bold"))

    def _on_chart_hover(self, event):
        found = None
        for i, (x0, x1, _, _, _) in enumerate(self._bars):
            if x0 <= event.x <= x1:
                found = i
                break
        if found != self._hovered_idx:
            self._hovered_idx = found
            self.draw_chart()

    def _on_chart_leave(self, event):
        if self._hovered_idx is not None:
            self._hovered_idx = None
            self.draw_chart()

    def stat_card(self, parent, title, val, icon, color, tint, col, padx, on_click=None):
        card = create_card_frame(parent, padding=14)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        top = tk.Frame(card, bg=T["surface"])
        top.pack(fill="x")
        badge = IconBadge(top, icon, color, tint, size=28)
        badge.pack(side="left")
        tk.Label(top, text=title, bg=T["surface"], fg=T["text_sec"], font=FONT_SMALL_BOLD).pack(side="left", padx=(8, 0))
        tk.Label(card, text=val, bg=T["surface"], font=(FONT_FAMILY, 17, "bold"), fg=T["text"]).pack(anchor="w", pady=(8, 0))
        tk.Frame(card, bg=color, height=3).pack(fill="x", pady=(10, 0))
        if on_click:
            widgets = [card, top, badge, badge.icon_lbl] + list(card.winfo_children()) + list(top.winfo_children())
            for w in widgets:
                w.config(cursor="hand2")
                w.bind("<Button-1>", lambda e, fn=on_click: fn())
                w.bind("<Enter>", lambda e, c=card, col_=color: c.config(highlightbackground=col_))
                w.bind("<Leave>", lambda e, c=card: c.config(highlightbackground=T["border"]))


# ================================================================ 2. SALES
class SalesPanel(tk.Frame):
    """Point of sale with one-click filter chips and cash/change calculator."""
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        self.cart = {}  # item_id -> {"name", "qty", "price", "stock"}
        self.cat_chips = {}
        self.sea_chips = {}
        self._grand_total = 0.0

        self.columnconfigure(0, weight=3, minsize=380)
        self.columnconfigure(1, weight=2, minsize=300)
        self.rowconfigure(0, weight=1)

        # === LEFT: catalog ===
        left = create_card_frame(self, padding=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        header(left, "Product Catalog", "Double-click to quick-add (+1)")

        self.search = SearchBar(left, self.load_items, show_dropdowns=False)
        self.search.pack(fill="x", pady=(0, 6))

        # Computer Vision Actions: Top-5 CBIR Visual Search & YOLOv8 Visual Checkout
        cv_row = tk.Frame(left, bg=T["surface"])
        cv_row.pack(fill="x", pady=(0, 6))
        ModernButton(cv_row, text="🔍 Search by Image", bg=COLOR_PURPLE, command=self.visual_search_popup,
                     pady=4, padx=8, font=FONT_SMALL_BOLD).pack(side="left", padx=(0, 6))
        ModernButton(cv_row, text="📷 Visual Checkout", bg=T["sidebar"], command=self.visual_checkout_popup,
                     pady=4, padx=8, font=FONT_SMALL_BOLD).pack(side="left")

        # One-click Category & Season Filter Chips
        chips_row = tk.Frame(left, bg=T["surface"])
        chips_row.pack(fill="x", pady=(0, 8))
        for cat in ["All"] + CATEGORIES:
            ch = FilterChip(chips_row, cat, lambda c=cat: self.select_category(c), active=(cat == "All"))
            ch.pack(side="left", padx=(0, 4))
            self.cat_chips[cat] = ch
        tk.Frame(chips_row, bg=T["border"], width=1, height=18).pack(side="left", padx=6)
        for sea in ["All", "Summer", "Winter"]:
            lbl = "All Seasons" if sea == "All" else sea
            ch = FilterChip(chips_row, lbl, lambda s=sea: self.select_season(s), active=(sea == "All"))
            ch.pack(side="left", padx=(0, 4))
            self.sea_chips[sea] = ch

        # Hook SearchBar reset so chips also reset to All
        orig_reset = self.search.reset
        def reset_all():
            for k, c in self.cat_chips.items(): c.set_active(k == "All")
            for k, c in self.sea_chips.items(): c.set_active(k == "All")
            orig_reset()
        self.search.reset = reset_all

        cols = ("ID", "Product Name", "Category", "Season", "Price", "Avail")
        frame, self.tree = make_tree(left, cols, [36, 128, 60, 68, 62, 46],
                                     ["center", "w", "center", "center", "e", "center"], height=8)
        frame.pack(fill="both", expand=True)
        self.empty_lbl = tk.Label(frame, text="", bg=T["surface"], fg=T["text_sec"], font=FONT_NORMAL)

        self.tree.bind("<Double-1>", lambda e: self.quick_add(1))
        self.tree.bind("<Return>", lambda e: self.quick_add(1))

        bar = tk.Frame(left, bg=T["surface"])
        bar.pack(fill="x", pady=(10, 0))
        ModernButton(bar, text="➕ Quick Add (+1)", command=lambda: self.quick_add(1), pady=6).pack(side="left", padx=(0, 6))
        ModernButton(bar, text="➕ Add Qty...", command=self.add_custom_qty, bg=T["sidebar"], pady=6).pack(side="left")
        tk.Label(bar, text="Ctrl+F: Search", font=FONT_SMALL, fg=T["text_sec"], bg=T["surface"]).pack(side="right")

        # === RIGHT: billing ===
        right = create_card_frame(self, padding=14)
        right.grid(row=0, column=1, sticky="nsew")
        header(right, "Current Order")

        btns = tk.Frame(right, bg=T["surface"])
        btns.pack(side="bottom", fill="x", pady=(8, 0))
        ModernButton(btns, text="✅  CONFIRM SALE & RECEIPT", bg=COLOR_SUCCESS, command=self.checkout, pady=9).pack(fill="x", side="bottom")
        row = tk.Frame(btns, bg=T["surface"])
        row.pack(fill="x", side="bottom", pady=(0, 6))
        for col_i, (txt, cmd, bg) in enumerate([
            ("+1", lambda: self.nudge_qty(1), COLOR_ACCENT),
            ("−1", lambda: self.nudge_qty(-1), COLOR_ACCENT),
            ("Qty", self.change_qty, T["sidebar"]),
            ("Remove", self.remove_line, COLOR_WARN),
            ("Clear", self.clear_cart, COLOR_DANGER),
        ]):
            row.columnconfigure(col_i, weight=1)
            ModernButton(row, text=txt, command=cmd, bg=bg, pady=5, padx=4, font=FONT_SMALL_BOLD).grid(
                row=0, column=col_i, sticky="ew", padx=(0 if col_i == 0 else 3, 0))

        # Total + Cash Received / Change Due Calculator
        total_box = tk.Frame(right, bg=T["surface_alt"], padx=12, pady=10)
        total_box.pack(side="bottom", fill="x", pady=(8, 0))
        self.total_lbl = tk.Label(total_box, text="{} 0".format(CURRENCY), font=(FONT_FAMILY, 20, "bold"),
                                  fg=COLOR_SUCCESS, bg=T["surface_alt"])
        self.total_lbl.pack(anchor="e")
        self.count_lbl = tk.Label(total_box, text="Grand Total (0 items)", font=FONT_SMALL,
                                  fg=T["text_sec"], bg=T["surface_alt"])
        self.count_lbl.pack(anchor="e")

        cash_row = tk.Frame(total_box, bg=T["surface_alt"])
        cash_row.pack(fill="x", pady=(8, 0))
        tk.Label(cash_row, text="Cash:", font=FONT_SMALL_BOLD, fg=T["text_sec"], bg=T["surface_alt"]).pack(side="left")
        self.cash_var = tk.StringVar()
        self.cash_var.trace_add("write", lambda *a: self.update_change())
        cash_e = styled_entry(cash_row)
        cash_e.config(textvariable=self.cash_var, width=10)
        cash_e.pack(side="left", padx=(6, 8), ipady=2)
        self.change_lbl = tk.Label(cash_row, text="Change: —", font=FONT_SMALL_BOLD,
                                   fg=T["text_sec"], bg=T["surface_alt"])
        self.change_lbl.pack(side="right")

        cart_cols = ("ID", "Item", "Qty", "Price", "Total")
        cframe, self.cart_tree = make_tree(right, cart_cols, [32, 102, 38, 56, 62],
                                           ["center", "w", "center", "e", "e"], height=7)
        cframe.pack(side="top", fill="both", expand=True)
        self.cart_empty = tk.Label(cframe, text="", bg=T["surface"], fg=T["text_sec"], font=FONT_SMALL)
        self.cart_tree.bind("<Delete>", lambda e: self.remove_line())

        self.load_items()
        self.refresh()

    def select_category(self, cat):
        for k, ch in self.cat_chips.items():
            ch.set_active(k == cat)
        self.search.set_category(cat)
        self.load_items()

    def select_season(self, sea):
        for k, ch in self.sea_chips.items():
            ch.set_active(k == sea)
        self.search.set_season(sea)
        self.load_items()

    def update_change(self):
        raw = self.cash_var.get().strip()
        if not raw or self._grand_total <= 0:
            self.change_lbl.config(text="Change: —", fg=T["text_sec"])
            return
        try:
            paid = float(raw)
        except ValueError:
            self.change_lbl.config(text="Invalid", fg=COLOR_DANGER)
            return
        diff = paid - self._grand_total
        if diff >= 0:
            self.change_lbl.config(text="Change: {} {}".format(CURRENCY, fmt(diff)), fg=COLOR_SUCCESS)
        else:
            self.change_lbl.config(text="Short: {} {}".format(CURRENCY, fmt(-diff)), fg=COLOR_DANGER)

    def available(self, item_id, stock):
        return stock - self.cart.get(item_id, {}).get("qty", 0)

    def load_items(self):
        prev_id = None
        sel = self.tree.selection()
        if sel:
            prev_id = self.tree.item(sel[0])["values"][0]
        rows = self.app.db.search_items(in_stock_only=True, **self.search.params())
        data = [(r["id"], r["name"], r["category"], r["season"], fmt(r["sale_price"]), self.available(r["id"], r["stock"]))
                for r in rows]
        fill_tree(self.tree, data, low_index=5, empty_label=self.empty_lbl,
                  empty_text="No in-stock items match your search.")
        if prev_id is not None:
            for k in self.tree.get_children():
                if self.tree.item(k)["values"][0] == prev_id:
                    self.tree.selection_set(k)
                    break

    def _selected_catalog_item(self):
        sel = self.tree.selection()
        if not sel:
            self.app.show_toast("Select an item from the catalog first.", "warn")
            return None
        return self.app.db.get_item(self.tree.item(sel[0])["values"][0])

    def quick_add(self, qty=1):
        item = self._selected_catalog_item()
        if not item:
            return
        avail = self.available(item["id"], item["stock"])
        if avail < qty:
            return self.app.show_toast("No more stock available for '{}'.".format(item["name"]), "warn")
        line = self.cart.setdefault(item["id"], {"name": item["name"], "qty": 0, "price": item["sale_price"], "stock": item["stock"]})
        line["qty"] += qty
        self.refresh()

    def add_custom_qty(self):
        item = self._selected_catalog_item()
        if not item:
            return
        avail = self.available(item["id"], item["stock"])
        if avail <= 0:
            return self.app.show_toast("No more stock available for '{}'.".format(item["name"]), "warn")
        qty = simpledialog.askinteger("Quantity", "Add '{}'\nPrice: {} {} | Available: {}".format(
            item["name"], CURRENCY, fmt(item["sale_price"]), avail), parent=self, minvalue=1, maxvalue=avail, initialvalue=1)
        if qty:
            line = self.cart.setdefault(item["id"], {"name": item["name"], "qty": 0, "price": item["sale_price"], "stock": item["stock"]})
            line["qty"] += qty
            self.refresh()

    def _selected_cart_id(self):
        sel = self.cart_tree.selection()
        if not sel:
            self.app.show_toast("Select a line in the current order first.", "warn")
            return None
        return self.cart_tree.item(sel[0])["values"][0]

    def nudge_qty(self, delta):
        iid = self._selected_cart_id()
        if iid is None:
            return
        line = self.cart[iid]
        new_q = line["qty"] + delta
        if new_q <= 0:
            self.cart.pop(iid, None)
        elif new_q > line["stock"]:
            return self.app.show_toast("Max stock reached ({}).".format(line["stock"]), "warn")
        else:
            line["qty"] = new_q
        self.refresh(select_id=iid if iid in self.cart else None)

    def change_qty(self):
        iid = self._selected_cart_id()
        if iid is None:
            return
        line = self.cart[iid]
        qty = simpledialog.askinteger("Change Quantity", "New quantity for '{}' (max {})".format(line["name"], line["stock"]),
                                      parent=self, minvalue=1, maxvalue=line["stock"], initialvalue=line["qty"])
        if qty:
            line["qty"] = qty
            self.refresh(select_id=iid)

    def remove_line(self):
        iid = self._selected_cart_id()
        if iid is not None:
            self.cart.pop(iid, None)
            self.refresh()

    def refresh(self, select_id=None):
        rows = [(iid, c["name"], c["qty"], fmt(c["price"]), fmt(c["qty"] * c["price"])) for iid, c in self.cart.items()]
        fill_tree(self.cart_tree, rows, empty_label=self.cart_empty, empty_text="Cart is empty — double-click an item to add")
        if select_id is not None:
            for k in self.cart_tree.get_children():
                if self.cart_tree.item(k)["values"][0] == select_id:
                    self.cart_tree.selection_set(k)
                    break
        self._grand_total = sum(c["qty"] * c["price"] for c in self.cart.values())
        count = sum(c["qty"] for c in self.cart.values())
        self.total_lbl.config(text="{} {}".format(CURRENCY, fmt(self._grand_total)))
        self.count_lbl.config(text="Grand Total ({} item{})".format(count, "" if count == 1 else "s"))
        self.update_change()
        self.load_items()

    def clear_cart(self):
        self.cart = {}
        self.cash_var.set("")
        self.refresh()

    def checkout(self):
        if not self.cart:
            return self.app.show_toast("Add at least one item to the order first.", "warn")
        try:
            receipt = self.app.db.create_sale([(iid, c["qty"]) for iid, c in self.cart.items()], self.app.user)
        except ValueError as err:
            self.clear_cart()
            return messagebox.showerror("Sale Failed", "{}\n\nThe order was not saved. Stock has been refreshed.".format(err))
        try:
            path = reports.save_receipt(receipt, self.app.db.get_shop_info(), RECEIPT_DIR)
            reports.open_file(path)
        except Exception as err:
            messagebox.showwarning("Receipt", "Sale saved, but the receipt could not be opened:\n{}".format(err))
        self.clear_cart()
        self.app.show_toast("Sale #{} completed — {} {}".format(receipt["receipt_id"][-6:], CURRENCY, fmt(receipt["grand_total"])))

    # ------------------------------------------------- Computer Vision POS
    def _add_item_by_id(self, item_id, qty=1):
        item = self.app.db.get_item(item_id)
        if not item or not item["active"]:
            return self.app.show_toast("Item no longer active.", "warn")
        in_cart = self.cart.get(item_id, {}).get("qty", 0)
        if in_cart + qty > item["stock"]:
            return self.app.show_toast("Only {} left in stock for '{}'.".format(item["stock"], item["name"]), "warn")
        self.cart[item_id] = {
            "name": item["name"], "qty": in_cart + qty,
            "price": item["sale_price"], "stock": item["stock"],
        }
        self.refresh(select_id=item_id)
        self.app.show_toast("Added '{}' to order.".format(item["name"]))

    def visual_search_popup(self):
        """Upgrade 2: Content-Based Image Retrieval (Top-5 Find Similar in POS)."""
        from vision.camera import capture_or_upload_image

        img = capture_or_upload_image(self, title="Visual Search — Capture or Upload Garment")
        if img is None:
            return
        vision = self.app.get_vision()
        res = vision.visual_search(img, top_k=CBIR_TOP_K, in_stock_only=True)
        self._show_visual_matches_modal(
            title="Top-{} Visually Similar Garments (CBIR)".format(CBIR_TOP_K),
            subtitle="Backend: {}  |  Query latency: {} ms  |  Indexed in-stock items: {}".format(
                res["backend"], res["latency_ms"], res["index_size"]
            ),
            matches=res["results"],
            preview_img=img,
        )

    def visual_checkout_popup(self):
        """Upgrade 3: Barcode-Free YOLOv8 Visual Checkout on the POS Counter."""
        from vision.camera import capture_or_upload_image

        vision = self.app.get_vision()
        img = capture_or_upload_image(
            self, title="Visual Checkout — Place Garment on Counter", live_detector=vision.detector
        )
        if img is None:
            return
        out = vision.visual_checkout(img, top_k=3)
        # Flatten unique top matches across detected ROIs
        seen, matches = set(), []
        for roi in out["rois"]:
            for m in roi["matches"]:
                if m["item_id"] not in seen:
                    seen.add(m["item_id"])
                    matches.append(m)
        self._show_visual_matches_modal(
            title="Visual Checkout — Detected Garments",
            subtitle="Detector: {} ({} ms, {} FPS)  |  CBIR: {}  |  {} object(s) detected".format(
                out["backend"], out["latency_ms"], out["fps"], out["cbir_backend"], len(out["rois"])
            ),
            matches=matches[:CBIR_TOP_K],
            preview_img=out.get("annotated_image") or img,
        )

    def _show_visual_matches_modal(self, title, subtitle, matches, preview_img=None):
        from PIL import Image as PILImage, ImageTk

        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.configure(bg=T["surface"])
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        dlg._thumbs = []

        tk.Label(dlg, text=title, font=(FONT_FAMILY, 14, "bold"), bg=T["surface"], fg=T["text"]).pack(
            anchor="w", padx=18, pady=(14, 2))
        tk.Label(dlg, text=subtitle, font=FONT_SMALL, bg=T["surface"], fg=T["text_sec"]).pack(
            anchor="w", padx=18, pady=(0, 10))

        body = tk.Frame(dlg, bg=T["surface"])
        body.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        if preview_img is not None:
            left = tk.Frame(body, bg=T["surface_alt"], padx=8, pady=8,
                            highlightthickness=1, highlightbackground=T["border"])
            left.pack(side="left", fill="y", padx=(0, 12))
            tk.Label(left, text="Query / Detection", font=FONT_SMALL_BOLD,
                     bg=T["surface_alt"], fg=T["text_sec"]).pack(pady=(0, 6))
            disp = preview_img.copy()
            disp.thumbnail((220, 260), PILImage.BILINEAR)
            tk_prev = ImageTk.PhotoImage(disp)
            dlg._thumbs.append(tk_prev)
            tk.Label(left, image=tk_prev, bg=T["surface_alt"]).pack()

        right = tk.Frame(body, bg=T["surface"])
        right.pack(side="left", fill="both", expand=True)

        if not matches:
            tk.Label(right, text="No indexed in-stock garment photos found yet.\n\n"
                                 "Add photos to items in Inventory (Edit -> Photo & AI Auto-Tag)\n"
                                 "to enable Top-5 visual matching.",
                     font=FONT_NORMAL, bg=T["surface"], fg=T["text_sec"], justify="center").pack(expand=True, pady=40)
        else:
            for rank, m in enumerate(matches, 1):
                row = tk.Frame(right, bg=T["surface_alt"], padx=10, pady=8,
                               highlightthickness=1, highlightbackground=T["border"])
                row.pack(fill="x", pady=(0, 6))

                if m.get("image_path") and os.path.exists(m["image_path"]):
                    try:
                        th = PILImage.open(m["image_path"]).convert("RGB")
                        th.thumbnail((48, 48), PILImage.BILINEAR)
                        tk_th = ImageTk.PhotoImage(th)
                        dlg._thumbs.append(tk_th)
                        tk.Label(row, image=tk_th, bg=T["surface_alt"]).pack(side="left", padx=(0, 10))
                    except Exception:
                        pass

                info = tk.Frame(row, bg=T["surface_alt"])
                info.pack(side="left", fill="x", expand=True)
                tk.Label(info, text="#{}  {}  ({:.1f}% match)".format(rank, m["name"], m["similarity"] * 100.0),
                         font=FONT_BOLD, bg=T["surface_alt"], fg=T["text"]).pack(anchor="w")
                meta = "{} • {} • {} {} • Stock: {}".format(
                    m["category"], m["season"], CURRENCY, fmt(m["sale_price"]), m["stock"]
                )
                if m.get("color") or m.get("apparel_type"):
                    meta += " • {} {}".format(m.get("color", ""), m.get("apparel_type", "")).strip()
                tk.Label(info, text=meta, font=FONT_SMALL, bg=T["surface_alt"], fg=T["text_sec"]).pack(anchor="w")

                ModernButton(
                    row, text="➕ Add", bg=COLOR_SUCCESS, pady=4, padx=10, font=FONT_SMALL_BOLD,
                    command=lambda iid=m["item_id"]: (self._add_item_by_id(iid, 1), dlg.destroy()),
                ).pack(side="right")

        ModernButton(dlg, text="Close", bg=T["sidebar"], command=dlg.destroy, pady=6).pack(
            fill="x", padx=18, pady=(0, 14))
        center_dialog(dlg, self.winfo_toplevel(), min_w=680, min_h=420)


# ============================================================= 3. INVENTORY
class InventoryPanel(tk.Frame):
    def __init__(self, parent, app, low_stock_only=False):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        card = create_card_frame(self, padding=14)
        card.pack(fill="both", expand=True)

        h = header(card, "Inventory Management", "Clothing items by Category & Season")
        ModernButton(h, text="➕ Add New Item", bg=COLOR_SUCCESS, command=lambda: self.popup(), pady=6).pack(side="right")

        self.search = SearchBar(card, self.load_data, show_low_stock=True, initial_low_stock=low_stock_only)
        self.search.pack(fill="x", pady=(0, 10))

        cols = ("ID", "Name", "Category", "Season", "Purchase", "Sale", "Profit/Unit", "Stock")
        frame, self.tree = make_tree(card, cols, [45, 200, 78, 86, 85, 85, 85, 62],
                                     ["center", "w", "center", "center", "e", "e", "e", "center"], height=8)
        frame.pack(fill="both", expand=True)
        self.empty_lbl = tk.Label(frame, text="", bg=T["surface"], fg=T["text_sec"], font=FONT_NORMAL)
        self.tree.bind("<Double-1>", lambda e: self.edit_item())

        bar = tk.Frame(card, bg=T["surface"])
        bar.pack(fill="x", pady=(10, 0))
        ModernButton(bar, text="✏️ Edit Item", command=self.edit_item, pady=6).pack(side="left", padx=(0, 8))
        ModernButton(bar, text="🗑️ Delete Item", command=self.delete_item, bg=COLOR_DANGER, pady=6).pack(side="left")
        self.summary = tk.Label(bar, text="", bg=T["surface"], fg=T["text_sec"], font=FONT_SMALL)
        self.summary.pack(side="right")

        self.load_data()

    def load_data(self):
        rows = self.app.db.search_items(**self.search.params())
        data = [(r["id"], r["name"], r["category"], r["season"], fmt(r["purchase_price"]), fmt(r["sale_price"]),
                 fmt(r["sale_price"] - r["purchase_price"]), r["stock"]) for r in rows]
        fill_tree(self.tree, data, low_index=7, empty_label=self.empty_lbl,
                  empty_text="No clothing items match your current filters.")
        self.summary.config(text="{} products  |  {:,} items in stock  |  red rows = low stock".format(
            len(rows), sum(r["stock"] for r in rows)))

    def _selected_id(self):
        sel = self.tree.selection()
        if not sel:
            self.app.show_toast("Select an item first.", "warn")
            return None
        return self.tree.item(sel[0])["values"][0]

    def edit_item(self):
        iid = self._selected_id()
        if iid is not None:
            self.popup(self.app.db.get_item(iid))

    def delete_item(self):
        iid = self._selected_id()
        if iid is None:
            return
        item = self.app.db.get_item(iid)
        if messagebox.askyesno("Confirm Delete", "Delete '{}'?\n\nIts sales and purchase history will be kept for reports.".format(item["name"])):
            self.app.db.deactivate_item(iid)
            self.load_data()
            self.app.show_toast("'{}' removed from active inventory.".format(item["name"]))

    def popup(self, item=None):
        from PIL import Image as PILImage, ImageTk

        top = tk.Toplevel(self)
        top.title("Edit Item" if item else "Add Item")
        top.configure(bg=T["surface"])
        top.transient(self.winfo_toplevel())
        top.grab_set()

        tk.Label(top, text="Edit Item #{}".format(item["id"]) if item else "Add New Item",
                 font=(FONT_FAMILY, 15, "bold"), bg=T["surface"], fg=T["text"]).pack(pady=(12, 8))
        body = tk.Frame(top, bg=T["surface"])
        body.pack(fill="both", expand=True, padx=24)

        # --- Upgrade 1: Garment Photo & AI Auto-Tag Strip ---
        cv_box = tk.Frame(body, bg=T["surface_alt"], padx=10, pady=8,
                          highlightthickness=1, highlightbackground=T["border"])
        cv_box.pack(fill="x", pady=(0, 10))
        thumb_lbl = tk.Label(cv_box, text="No\nPhoto", width=8, height=3, bg=T["bg"],
                             fg=T["text_sec"], font=(FONT_FAMILY, 8))
        thumb_lbl.pack(side="left", padx=(0, 10))
        cv_right = tk.Frame(cv_box, bg=T["surface_alt"])
        cv_right.pack(side="left", fill="x", expand=True)
        ai_status = tk.Label(cv_right, text="Capture/upload a garment photo to auto-fill attributes & enable POS visual search.",
                             font=(FONT_FAMILY, 8), bg=T["surface_alt"], fg=T["text_sec"], anchor="w", wraplength=280, justify="left")
        ai_status.pack(fill="x", pady=(0, 4))

        photo_state = {
            "pil": None,
            "path": (item["image_path"] if item and "image_path" in item.keys() else "") or "",
            "tk": None,
        }

        def show_thumb(pil_img):
            th = pil_img.copy()
            th.thumbnail((56, 56), PILImage.BILINEAR)
            tk_img = ImageTk.PhotoImage(th)
            photo_state["tk"] = tk_img
            thumb_lbl.config(image=tk_img, text="", width=56, height=56)

        if photo_state["path"] and os.path.exists(photo_state["path"]):
            try:
                show_thumb(PILImage.open(photo_state["path"]).convert("RGB"))
            except Exception:
                pass

        field_label(body, "Item Name")
        name = styled_entry(body); name.pack(fill="x", ipady=5, pady=(0, 8))

        row1 = tk.Frame(body, bg=T["surface"])
        row1.pack(fill="x", pady=(0, 8))
        row1.columnconfigure(0, weight=1); row1.columnconfigure(1, weight=1)
        f_cat = tk.Frame(row1, bg=T["surface"]); f_cat.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        field_label(f_cat, "Category")
        cat = readonly_combo(f_cat, CATEGORIES); cat.pack(fill="x")
        f_sea = tk.Frame(row1, bg=T["surface"]); f_sea.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        field_label(f_sea, "Season")
        sea = readonly_combo(f_sea, SEASONS); sea.pack(fill="x")

        row2 = tk.Frame(body, bg=T["surface"])
        row2.pack(fill="x", pady=(0, 8))
        row2.columnconfigure(0, weight=1); row2.columnconfigure(1, weight=1)
        f_col = tk.Frame(row2, bg=T["surface"]); f_col.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        field_label(f_col, "Color (AI / Manual)")
        color_ent = styled_entry(f_col); color_ent.pack(fill="x", ipady=4)
        f_typ = tk.Frame(row2, bg=T["surface"]); f_typ.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        field_label(f_typ, "Apparel Type (AI / Manual)")
        atype = readonly_combo(f_typ, [""] + APPAREL_TYPES, default=""); atype.pack(fill="x")

        row3 = tk.Frame(body, bg=T["surface"])
        row3.pack(fill="x", pady=(0, 8))
        row3.columnconfigure(0, weight=1); row3.columnconfigure(1, weight=1)
        f_pp = tk.Frame(row3, bg=T["surface"]); f_pp.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        field_label(f_pp, "Purchase Price ({})".format(CURRENCY))
        pp = styled_entry(f_pp); pp.pack(fill="x", ipady=5)
        f_sp = tk.Frame(row3, bg=T["surface"]); f_sp.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        field_label(f_sp, "Sale Price ({})".format(CURRENCY))
        sp = styled_entry(f_sp); sp.pack(fill="x", ipady=5)

        field_label(body, "🔒 Current Stock (changes via Sales / Stock Entry)" if item else "Opening Stock")
        st = styled_entry(body); st.pack(fill="x", ipady=5, pady=(0, 8))

        def run_photo_autotag():
            from vision.camera import capture_or_upload_image

            img = capture_or_upload_image(top, title="Garment Photo — AI Auto-Tagging")
            if img is None:
                return
            photo_state["pil"] = img
            show_thumb(img)
            ai_status.config(text="Running offline AI attribute recognition...", fg=COLOR_ACCENT)

            def _on_pred(pred):
                cat.set(pred["category"])
                sea.set(pred["season"])
                color_ent.delete(0, "end"); color_ent.insert(0, pred["color"])
                atype.set(pred["apparel_type"])
                if not name.get().strip():
                    name.insert(0, "{} {} {}".format(pred["color"], pred["category"], pred["apparel_type"]))
                ai_status.config(
                    text="AI ({}, {} ms): {} {:.0f}% • {} {:.0f}% • {} {:.0f}% • {}".format(
                        pred["backend"], pred["latency_ms"],
                        pred["category"], pred["category_conf"] * 100,
                        pred["season"], pred["season_conf"] * 100,
                        pred["apparel_type"], pred["apparel_type_conf"] * 100,
                        pred["color"],
                    ),
                    fg=COLOR_SUCCESS,
                )

            vision = self.app.get_vision()
            vision.run_async(
                top,
                lambda: vision.auto_tag(img),
                on_done=_on_pred,
                on_error=lambda e: ai_status.config(text="AI tagging error: {}".format(e), fg=COLOR_DANGER),
            )

        ModernButton(cv_right, text="📷 Photo & AI Auto-Tag", bg=COLOR_PURPLE,
                     command=run_photo_autotag, pady=4, padx=10, font=FONT_SMALL_BOLD).pack(anchor="w")

        if item:
            name.insert(0, item["name"]); cat.set(item["category"]); sea.set(item["season"])
            color_ent.insert(0, (item["color"] if "color" in item.keys() else "") or "")
            atype.set((item["apparel_type"] if "apparel_type" in item.keys() else "") or "")
            pp.insert(0, item["purchase_price"]); sp.insert(0, item["sale_price"])
            st.insert(0, item["stock"]); st.config(state="disabled")
        else:
            st.insert(0, "0")
        name.focus_set()

        def save():
            try:
                if float(sp.get() or 0) < float(pp.get() or 0):
                    if not messagebox.askyesno("Loss Warning", "Sale price is lower than purchase price.\nSave anyway?", parent=top):
                        return
                saved_img_path = photo_state["path"]
                if photo_state["pil"] is not None:
                    saved_img_path = self.app.get_vision().save_item_image(
                        photo_state["pil"], item_id=(item["id"] if item else None)
                    )
                if item:
                    self.app.db.update_item(
                        item["id"], name.get(), cat.get(), sea.get(), pp.get(), sp.get(),
                        color=color_ent.get(), apparel_type=atype.get(), image_path=saved_img_path,
                    )
                    target_id = item["id"]
                else:
                    target_id = self.app.db.add_item(
                        name.get(), cat.get(), sea.get(), pp.get(), sp.get(), st.get() or 0, self.app.user,
                        color=color_ent.get(), apparel_type=atype.get(), image_path=saved_img_path,
                    )
                if saved_img_path and os.path.exists(saved_img_path):
                    try:
                        self.app.get_vision().index_item_photo(target_id, saved_img_path)
                    except Exception:
                        pass
            except ValueError as err:
                return messagebox.showerror("Invalid Input", str(err), parent=top)
            self.load_data()
            top.destroy()
            self.app.show_toast("Item updated." if item else "New item added & indexed for Visual Search.")

        ModernButton(top, text="SAVE ITEM", command=save, pady=8).pack(fill="x", padx=24, pady=(10, 16))
        center_dialog(top, self.winfo_toplevel(), min_w=470, min_h=540, on_submit=save)


# ======================================================== 4. STOCK ENTRY
class PurchasePanel(tk.Frame):
    """Purchased items are added to inventory using the stored purchase price."""
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        self.items_map = {}

        self.columnconfigure(0, weight=0, minsize=280)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        card = create_card_frame(self, padding=16)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(card, text="🚚 Stock Entry", font=(FONT_FAMILY, 16, "bold"), bg=T["surface"], fg=T["text"]).pack(anchor="w", pady=(0, 14))

        field_label(card, "Filter by Category")
        self.cat = readonly_combo(card, ["All"] + CATEGORIES)
        self.cat.pack(fill="x", pady=(0, 10))
        self.cat.bind("<<ComboboxSelected>>", lambda e: self.load_items())

        field_label(card, "Select Item")
        self.item_combo = readonly_combo(card, [], default="", width=24)
        self.item_combo.pack(fill="x", pady=(0, 12))
        self.item_combo.bind("<<ComboboxSelected>>", lambda e: self.show_item())

        info = tk.Frame(card, bg=T["surface_alt"], padx=12, pady=10)
        info.pack(fill="x", pady=(0, 10))
        info.columnconfigure(1, weight=1)
        self.info_lbls = {}
        for i, key in enumerate(["Purchase Price", "Sale Price", "Current Stock"]):
            tk.Label(info, text=key + ":", bg=T["surface_alt"], fg=T["text_sec"], font=FONT_SMALL).grid(row=i, column=0, sticky="w", pady=2)
            lbl = tk.Label(info, text="-", bg=T["surface_alt"], fg=T["text"], font=FONT_SMALL_BOLD)
            lbl.grid(row=i, column=1, sticky="e")
            self.info_lbls[key] = lbl
        tk.Label(card, text="Prices come from Inventory (read-only here).", bg=T["surface"],
                 fg=T["text_sec"], font=(FONT_FAMILY, 8)).pack(anchor="w", pady=(0, 10))

        field_label(card, "Quantity Purchased")
        self.qty = tk.StringVar()
        self.qty.trace_add("write", lambda *a: self.update_total())
        q = styled_entry(card); q.config(textvariable=self.qty); q.pack(fill="x", ipady=6, pady=(0, 10))
        q.bind("<Return>", lambda e: self.save())

        self.total_lbl = tk.Label(card, text="Total Cost: {} 0".format(CURRENCY), bg=T["surface"], fg=COLOR_SUCCESS, font=FONT_TITLE)
        self.total_lbl.pack(anchor="w", pady=(0, 14))

        ModernButton(card, text="ADD TO STOCK", command=self.save, pady=8).pack(fill="x", pady=(0, 6))
        ModernButton(card, text="🔍 Inspect Quality (CV)", bg=COLOR_PURPLE, command=self.inspect_quality_popup, pady=6).pack(fill="x")

        rec = create_card_frame(self, padding=14)
        rec.grid(row=0, column=1, sticky="nsew")
        header(rec, "Recent Purchases")
        cols = ("Date", "Item", "Qty", "Unit Cost", "Total Cost", "QA", "By")
        frame, self.tree = make_tree(rec, cols, [98, 118, 38, 62, 68, 52, 50],
                                     ["center", "w", "center", "e", "e", "center", "center"], height=8)
        frame.pack(fill="both", expand=True)
        self.empty_lbl = tk.Label(frame, text="", bg=T["surface"], fg=T["text_sec"], font=FONT_NORMAL)

        self.load_items()
        self.load_recent()

    def load_items(self):
        rows = self.app.db.search_items(category=self.cat.get())
        self.items_map = {"#{} - {} ({}/{})".format(r["id"], r["name"], r["category"], r["season"]): r["id"] for r in rows}
        self.item_combo["values"] = list(self.items_map.keys())
        self.item_combo.set("")
        self.show_item()

    def current_item(self):
        iid = self.items_map.get(self.item_combo.get())
        return self.app.db.get_item(iid) if iid else None

    def show_item(self):
        it = self.current_item()
        self.info_lbls["Purchase Price"].config(text="{} {}".format(CURRENCY, fmt(it["purchase_price"])) if it else "-")
        self.info_lbls["Sale Price"].config(text="{} {}".format(CURRENCY, fmt(it["sale_price"])) if it else "-")
        self.info_lbls["Current Stock"].config(text=str(it["stock"]) if it else "-")
        self.update_total()

    def update_total(self):
        it = self.current_item()
        try:
            q = int(self.qty.get())
        except ValueError:
            q = 0
        total = q * it["purchase_price"] if it else 0
        self.total_lbl.config(text="Total Cost: {} {}".format(CURRENCY, fmt(total)))

    def load_recent(self):
        rows = self.app.db.recent_purchases(30)
        fill_tree(self.tree, [(r["date"], r["name"] or "-", r["quantity"], fmt(r["purchase_price"]),
                               fmt(r["total_cost"]), r["qa_status"] if "qa_status" in r.keys() else "-",
                               r["added_by"] or "-") for r in rows],
                  empty_label=self.empty_lbl, empty_text="No purchases recorded yet.")

    def save(self):
        it = self.current_item()
        if not it:
            return messagebox.showerror("Error", "Select an item.")
        qty_val = self.qty.get()
        try:
            total = self.app.db.add_purchase(it["id"], qty_val, self.app.user)
        except ValueError as err:
            return messagebox.showerror("Invalid Data", str(err))
        self.qty.set("")
        self.show_item()
        self.load_recent()
        self.app.show_toast("Added {} x '{}' ({} {}).".format(qty_val, it["name"], CURRENCY, fmt(total)))

    def inspect_quality_popup(self):
        """Upgrade 3: Stock Entry fabric defect detection (tears/stains) via CV."""
        from PIL import Image as PILImage, ImageTk
        from vision.camera import capture_or_upload_image

        it = self.current_item()
        if not it:
            return messagebox.showwarning("Select Item", "Select a clothing item first to run quality inspection.")
        img = capture_or_upload_image(self, title="Fabric Quality Inspection — {}".format(it["name"]))
        if img is None:
            return

        res = self.app.get_vision().inspect_stock_quality(img, item_id=it["id"], user=self.app.user, save_log=True)

        dlg = tk.Toplevel(self)
        dlg.title("Quality Inspection Result")
        dlg.configure(bg=T["surface"])
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()

        status_color = COLOR_DANGER if res["status"] == "FLAGGED" else COLOR_SUCCESS
        tk.Label(dlg, text="QA Status: {}".format(res["status"]), font=(FONT_FAMILY, 16, "bold"),
                 bg=T["surface"], fg=status_color).pack(pady=(14, 2))
        tk.Label(dlg, text="Item: {}  |  Backend: {} ({} ms)  |  Defects: {}".format(
            it["name"], res["backend"], res["latency_ms"], len(res["defects"])
        ), font=FONT_SMALL, bg=T["surface"], fg=T["text_sec"]).pack(pady=(0, 10))

        disp = res["annotated_image"].copy()
        disp.thumbnail((420, 300), PILImage.BILINEAR)
        tk_img = ImageTk.PhotoImage(disp)
        dlg._img = tk_img
        tk.Label(dlg, image=tk_img, bg=T["surface_alt"]).pack(padx=18, pady=(0, 10))

        if res["defects"]:
            summary = "\n".join("• {} ({:.0f}% conf) at {}".format(d["type"], d["conf"] * 100, d["bbox"])
                                for d in res["defects"])
        else:
            summary = "No fabric stains, tears, or holes detected. Safe to add to stock."
        tk.Label(dlg, text=summary, font=FONT_SMALL, bg=T["surface"], fg=T["text"], justify="left").pack(
            padx=18, pady=(0, 12))
        ModernButton(dlg, text="Close", bg=T["sidebar"], command=dlg.destroy, pady=6).pack(
            fill="x", padx=18, pady=(0, 14))
        center_dialog(dlg, self.winfo_toplevel(), min_w=480, min_h=460)
        self.load_recent()
        self.app.show_toast("QA logged: {} ({})".format(it["name"], res["status"]),
                            "warn" if res["status"] == "FLAGGED" else "success")


# ================================================================ 5. REPORTS
class ClickableCalendar(tk.Frame):
    """Interactive monthly calendar grid powered by Python's built-in `calendar` module."""
    def __init__(self, parent, on_select, get_sale_days):
        super().__init__(parent, bg=T["surface_alt"], padx=6, pady=6)
        self.on_select = on_select
        self.get_sale_days = get_sale_days
        self.year = datetime.date.today().year
        self.month = datetime.date.today().month
        self.day = datetime.date.today().day
        self.kind = "Daily"

        nav = tk.Frame(self, bg=T["surface_alt"])
        nav.pack(fill="x", pady=(0, 4))
        tk.Button(nav, text="‹", font=FONT_BOLD, bg=T["chip_bg"], fg=T["text"], relief="flat",
                  bd=0, width=3, cursor="hand2", command=lambda: self.shift_month(-1)).pack(side="left")
        self.title_lbl = tk.Label(nav, text="", font=FONT_SMALL_BOLD, bg=T["surface_alt"], fg=T["text"])
        self.title_lbl.pack(side="left", expand=True)
        tk.Button(nav, text="›", font=FONT_BOLD, bg=T["chip_bg"], fg=T["text"], relief="flat",
                  bd=0, width=3, cursor="hand2", command=lambda: self.shift_month(1)).pack(side="right")

        self.grid_frame = tk.Frame(self, bg=T["surface_alt"])
        self.grid_frame.pack(fill="x")
        for i in range(7):
            self.grid_frame.columnconfigure(i, weight=1)

    def shift_month(self, delta):
        m = self.month + delta
        y = self.year
        if m < 1:
            m, y = 12, y - 1
        elif m > 12:
            m, y = 1, y + 1
        last = calendar.monthrange(y, m)[1]
        self.on_select(y, m, min(self.day, last))

    def render(self, year, month, day, kind="Daily"):
        self.year, self.month, self.day, self.kind = int(year), int(month), int(day), kind
        self.title_lbl.config(text="{} {}".format(calendar.month_name[self.month], self.year))
        for w in self.grid_frame.winfo_children():
            w.destroy()

        for i, dn in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            tk.Label(self.grid_frame, text=dn, font=(FONT_FAMILY, 7, "bold"),
                     bg=T["surface_alt"], fg=T["text_sec"]).grid(row=0, column=i, pady=(0, 2))

        sale_days = self.get_sale_days(self.year, self.month)
        today = datetime.date.today()
        cal = calendar.Calendar(firstweekday=calendar.MONDAY)
        weeks = cal.monthdayscalendar(self.year, self.month)

        # Find which week contains the selected day (for Weekly highlight)
        sel_week = None
        if kind == "Weekly":
            for wi, wk in enumerate(weeks):
                if self.day in wk:
                    sel_week = wi
                    break

        for r, wk in enumerate(weeks, start=1):
            for c, d in enumerate(wk):
                if d == 0:
                    tk.Label(self.grid_frame, text="", bg=T["surface_alt"]).grid(row=r, column=c)
                    continue
                is_sel = (d == self.day and kind in ("Daily", "Weekly"))
                in_wk = (sel_week == r - 1 and kind == "Weekly")
                is_today = (self.year == today.year and self.month == today.month and d == today.day)
                has_sale = d in sale_days

                bg = COLOR_ACCENT if is_sel else (T["cal_week"] if in_wk else T["surface_alt"])
                fg = COLOR_WHITE if is_sel else (COLOR_ACCENT if is_today else T["text"])
                txt = "{}•".format(d) if has_sale else str(d)
                btn = tk.Label(self.grid_frame, text=txt, font=(FONT_FAMILY, 8, "bold" if (is_sel or is_today) else "normal"),
                               bg=bg, fg=fg, cursor="hand2", pady=2)
                btn.grid(row=r, column=c, sticky="nsew", padx=1, pady=1)
                btn.bind("<Button-1>", lambda e, day_=d: self.on_select(self.year, self.month, day_))


class ReportsPanel(tk.Frame):
    """Daily / Weekly / Monthly / Yearly / Custom reports with clickable calendar & live KPIs."""
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        self.report_text = ""
        self.period = None
        today = datetime.date.today()

        self.columnconfigure(0, weight=0, minsize=245)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # ----- Left: controls + interactive calendar -----
        ctrl = create_card_frame(self, padding=14)
        ctrl.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(ctrl, text="📈 Reports", font=(FONT_FAMILY, 16, "bold"), bg=T["surface"], fg=T["text"]).pack(anchor="w", pady=(0, 8))

        field_label(ctrl, "Report Type")
        self.kind = readonly_combo(ctrl, reports.REPORT_TYPES, default="Daily")
        self.kind.pack(fill="x", pady=(0, 8))
        self.kind.bind("<<ComboboxSelected>>", lambda e: self.on_kind())

        self.date_frame = tk.Frame(ctrl, bg=T["surface"])
        self.date_frame.pack(fill="x")
        row = tk.Frame(self.date_frame, bg=T["surface"])
        row.pack(fill="x", pady=(0, 6))
        years = [str(y) for y in range(today.year - 5, today.year + 1)][::-1]
        self.year = self._small_combo(row, "Year", years, str(today.year), 5)
        self.month = self._small_combo(row, "Month", list(calendar.month_name)[1:], calendar.month_name[today.month], 9)
        self.day = self._small_combo(row, "Day", [], str(today.day), 3)
        self.update_days()

        self.cal_widget = ClickableCalendar(self.date_frame, self._on_cal_pick, self.app.db.sale_days_in_month)
        self.cal_widget.pack(fill="x", pady=(0, 6))
        tk.Label(self.date_frame, text="• = day with sales  (click any date)", font=(FONT_FAMILY, 7),
                 bg=T["surface"], fg=T["text_sec"]).pack(anchor="w", pady=(0, 6))

        self.custom_frame = tk.Frame(ctrl, bg=T["surface"])
        field_label(self.custom_frame, "From (YYYY-MM-DD)")
        self.c_from = styled_entry(self.custom_frame); self.c_from.pack(fill="x", ipady=4, pady=(0, 6))
        self.c_from.insert(0, today.replace(day=1).isoformat())
        field_label(self.custom_frame, "To (YYYY-MM-DD)")
        self.c_to = styled_entry(self.custom_frame); self.c_to.pack(fill="x", ipady=4, pady=(0, 8))
        self.c_to.insert(0, today.isoformat())
        self.c_from.bind("<Return>", lambda e: self.generate())
        self.c_to.bind("<Return>", lambda e: self.generate())

        self.sec_frame = tk.Frame(ctrl, bg=T["surface"])
        self.sec_frame.pack(fill="x")
        field_label(self.sec_frame, "Section")
        self.section = readonly_combo(self.sec_frame, reports.SECTIONS, default="All")
        self.section.pack(fill="x", pady=(0, 10))
        self.section.bind("<<ComboboxSelected>>", lambda e: self.generate())

        ModernButton(self.sec_frame, text="🔄 Refresh Report", command=self.generate, pady=5).pack(fill="x", pady=2)
        ModernButton(self.sec_frame, text="💾 Save as TXT", command=self.save_txt, bg=T["sidebar"], pady=5).pack(fill="x", pady=2)
        ModernButton(self.sec_frame, text="📄 Save as PDF", command=self.save_pdf, bg=T["sidebar"], pady=5).pack(fill="x", pady=2)
        ModernButton(self.sec_frame, text="🖨️ Print Report", command=self.print_report, bg=COLOR_SUCCESS, pady=5).pack(fill="x", pady=2)

        # ----- Right: live KPI summary strip + scrollable printable report -----
        right = tk.Frame(self, bg=T["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        kpi_bar = tk.Frame(right, bg=T["bg"])
        kpi_bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.kpi_vals = {}
        kpi_defs = [
            ("revenue", "Revenue", COLOR_SUCCESS),
            ("profit", "Net Profit", COLOR_PURPLE),
            ("sold", "Sold Items", COLOR_ACCENT),
            ("purchased", "Purchased", COLOR_WARN),
        ]
        for i, (key, title, col) in enumerate(kpi_defs):
            kpi_bar.columnconfigure(i, weight=1, uniform="rkpi")
            kc = create_card_frame(kpi_bar, padding=10)
            kc.grid(row=0, column=i, sticky="nsew", padx=(0, 0 if i == 3 else 10))
            tk.Label(kc, text=title, font=(FONT_FAMILY, 8, "bold"), bg=T["surface"], fg=T["text_sec"]).pack(anchor="w")
            v = tk.Label(kc, text="0", font=(FONT_FAMILY, 13, "bold"), bg=T["surface"], fg=T["text"])
            v.pack(anchor="w", pady=(2, 4))
            tk.Frame(kc, bg=col, height=2).pack(fill="x")
            self.kpi_vals[key] = v

        out = create_card_frame(right, padding=12)
        out.grid(row=1, column=0, sticky="nsew")
        out.rowconfigure(0, weight=1)
        out.columnconfigure(0, weight=1)
        self.text = tk.Text(out, font=(FONT_MONO, 10), bg=T["surface_alt"], fg=T["text"],
                            relief="flat", padx=12, pady=12, wrap="none", width=40, height=12)
        vsb = ttk.Scrollbar(out, orient="vertical", command=self.text.yview)
        hsb = ttk.Scrollbar(out, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self.generate()

    def _small_combo(self, parent, label, values, default, width):
        f = tk.Frame(parent, bg=T["surface"])
        f.pack(side="left", padx=(0, 5))
        field_label(f, label)
        cb = readonly_combo(f, values, default=default, width=width)
        cb.pack()
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_date_change())
        return cb

    def _on_cal_pick(self, y, m, d):
        if str(y) not in self.year["values"]:
            self.year["values"] = sorted(set(list(self.year["values"]) + [str(y)]), reverse=True)
        self.year.set(str(y))
        self.month.set(calendar.month_name[m])
        self.update_days()
        self.day.set(str(d))
        self.generate()

    def _on_date_change(self):
        self.update_days()
        self.generate()

    def month_num(self):
        return list(calendar.month_name).index(self.month.get())

    def update_days(self):
        days_in_month = calendar.monthrange(int(self.year.get()), self.month_num())[1]
        self.day["values"] = [str(d) for d in range(1, days_in_month + 1)]
        if int(self.day.get() or 1) > days_in_month:
            self.day.set(str(days_in_month))

    def on_kind(self):
        kind = self.kind.get()
        self.date_frame.pack_forget(); self.custom_frame.pack_forget(); self.sec_frame.pack_forget()
        if kind == "Custom":
            self.custom_frame.pack(fill="x")
        else:
            self.date_frame.pack(fill="x")
            self.month.config(state="disabled" if kind == "Yearly" else "readonly")
            self.day.config(state="disabled" if kind in ("Yearly", "Monthly") else "readonly")
        self.sec_frame.pack(fill="x")
        if kind != "Custom":
            self.generate()

    def generate(self):
        kind = self.kind.get()
        try:
            cs = ce = None
            if kind == "Custom":
                try:
                    cs = datetime.datetime.strptime(self.c_from.get().strip(), "%Y-%m-%d").date()
                    ce = datetime.datetime.strptime(self.c_to.get().strip(), "%Y-%m-%d").date()
                except ValueError:
                    raise ValueError("Dates must be in YYYY-MM-DD format.")
            start, end = reports.period_range(kind, self.year.get(), self.month_num(), self.day.get(), cs, ce)
        except ValueError as err:
            return messagebox.showerror("Invalid Period", str(err))

        if kind != "Custom":
            self.cal_widget.render(self.year.get(), self.month_num(), self.day.get(), kind)

        data = self.app.db.report_data(start, end)
        self.kpi_vals["revenue"].config(text="{} {}".format(CURRENCY, fmt(data["revenue"])))
        self.kpi_vals["profit"].config(text="{} {}".format(CURRENCY, fmt(data["profit"])))
        self.kpi_vals["sold"].config(text="{:,}".format(data["sold_qty"]))
        self.kpi_vals["purchased"].config(text="{:,}".format(data["purchased_qty"]))

        self.period = (kind, start)
        self.report_text = reports.build_report(data, kind, start, end, self.section.get(),
                                                self.app.db.get_shop_info(), self.app.user)
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", self.report_text)
        self.text.config(state="disabled")

    def _ensure(self):
        if not self.report_text:
            self.generate()
        return bool(self.report_text)

    def save_txt(self):
        if self._ensure():
            path = reports.export_txt(self.report_text, *self.period)
            self.app.show_toast("TXT report saved.")
            reports.open_file(path)

    def save_pdf(self):
        if self._ensure():
            path = reports.export_pdf(self.report_text, *self.period)
            if not path:
                return messagebox.showwarning("PDF Unavailable", "PDF export needs the optional 'fpdf' package.\nUse 'Save as TXT' or 'Print' instead.")
            self.app.show_toast("PDF report saved.")
            reports.open_file(path)

    def print_report(self):
        if self._ensure():
            path = reports.export_txt(self.report_text, *self.period)
            try:
                reports.print_file(path)
                self.app.show_toast("Report sent to printer.")
            except OSError as err:
                messagebox.showerror("Print Failed", "Could not print: {}\nThe report was saved at:\n{}".format(err, path))


# =============================================================== 6. SETTINGS
class SettingsPanel(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app

        card = create_card_frame(self, padding=28)
        card.place(relx=0.5, rely=0.5, anchor="center", width=500)
        tk.Label(card, text="⚙ Store Settings", font=(FONT_FAMILY, 18, "bold"), bg=T["surface"], fg=T["text"]).pack(pady=(0, 4))
        tk.Label(card, text="Entered once — used on receipts, reports, login & dashboard.", font=FONT_SMALL,
                 bg=T["surface"], fg=T["text_sec"]).pack(pady=(0, 18))

        info = app.db.get_shop_info()
        self.entries = {}
        for key, label in [("name", "Shop Name"), ("address", "Address"), ("phone", "Phone"), ("terms", "Receipt Terms")]:
            field_label(card, label)
            e = styled_entry(card)
            e.pack(fill="x", ipady=6, pady=(0, 10))
            e.insert(0, info.get(key) or "")
            self.entries[key] = e

        ModernButton(card, text="SAVE CHANGES", command=self.save, pady=8).pack(fill="x", pady=(8, 6))
        ModernButton(card, text="🔑 Change My Password", command=self.change_password, bg=T["sidebar"], pady=6).pack(fill="x", pady=(0, 6))

        maint = tk.Frame(card, bg=T["surface"])
        maint.pack(fill="x")
        maint.columnconfigure(0, weight=1); maint.columnconfigure(1, weight=1); maint.columnconfigure(2, weight=1)
        ModernButton(maint, text="💾 Backup DB", command=self.backup_db, bg=COLOR_SUCCESS, pady=6, padx=4, font=FONT_SMALL_BOLD).grid(
            row=0, column=0, sticky="ew", padx=(0, 3))
        ModernButton(maint, text="♻️ Restore DB", command=self.restore_db, bg=COLOR_WARN, pady=6, padx=4, font=FONT_SMALL_BOLD).grid(
            row=0, column=1, sticky="ew", padx=3)
        ModernButton(maint, text="🧠 Re-index CV", command=self.reindex_cv, bg=COLOR_PURPLE, pady=6, padx=4, font=FONT_SMALL_BOLD).grid(
            row=0, column=2, sticky="ew", padx=(3, 0))

    def save(self):
        try:
            self.app.db.update_shop_info(*(self.entries[k].get() for k in ("name", "address", "phone", "terms")))
        except ValueError as err:
            return messagebox.showerror("Error", str(err))
        self.app.refresh_shop_title()
        self.app.show_toast("Store settings saved.")

    def change_password(self):
        old = simpledialog.askstring("Change Password", "Current password:", show="•", parent=self)
        if old is None:
            return
        if not self.app.db.authenticate(self.app.user, old):
            return messagebox.showerror("Error", "Current password is incorrect.")
        new = simpledialog.askstring("Change Password", "New password (min 4 chars):", show="•", parent=self)
        if not new:
            return
        confirm = simpledialog.askstring("Change Password", "Confirm new password:", show="•", parent=self)
        if confirm != new:
            return messagebox.showerror("Error", "Passwords do not match.")
        uid = [u["id"] for u in self.app.db.list_users() if u["username"] == self.app.user][0]
        try:
            self.app.db.reset_password(uid, new)
        except ValueError as err:
            return messagebox.showerror("Error", str(err))
        self.app.show_toast("Password changed.")

    def backup_db(self):
        try:
            path = self.app.db.create_backup()
            self.app.db.log_audit(self.app.user, "BACKUP", "database", os.path.basename(path))
            self.app.show_toast("Backup saved: {}".format(os.path.basename(path)))
        except Exception as err:
            messagebox.showerror("Backup Failed", str(err))

    def restore_db(self):
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            parent=self,
            title="Select Database Backup to Restore",
            initialdir=BACKUP_DIR if os.path.exists(BACKUP_DIR) else BASE_DIR,
            filetypes=[("SQLite Backup", "*.db"), ("All Files", "*.*")],
        )
        if not path:
            return
        if not messagebox.askyesno(
            "Confirm Restore",
            "Restore database from:\n{}\n\nCurrent data will be replaced (a safety backup will be created first). Continue?".format(
                os.path.basename(path)
            ),
            parent=self,
        ):
            return
        try:
            self.app.db.create_backup()
            self.app.db.restore_backup(path, username=self.app.user)
            self.app.refresh_shop_title()
            self.app.show_toast("Database restored from {}.".format(os.path.basename(path)))
        except Exception as err:
            messagebox.showerror("Restore Failed", str(err))

    def reindex_cv(self):
        try:
            count = self.app.get_vision().cbir.reindex_all()
            self.app.show_toast("Re-indexed {} garment photo(s) for Visual Search.".format(count))
        except Exception as err:
            messagebox.showerror("Re-index Failed", str(err))


# ======================================================= 7. USER MANAGEMENT
class UserManagementPanel(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=T["bg"])
        self.app = app
        card = create_card_frame(self, padding=14)
        card.pack(fill="both", expand=True)

        h = header(card, "User Management", "Admin registers and manages system users")
        ModernButton(h, text="➕ Register New User", bg=COLOR_SUCCESS, command=self.add_user, pady=6).pack(side="right")

        frame, self.tree = make_tree(card, ("ID", "Username", "Role"), [60, 260, 110], ["center", "w", "center"], height=8, hscroll=False)
        frame.pack(fill="both", expand=True)

        bar = tk.Frame(card, bg=T["surface"])
        bar.pack(fill="x", pady=(10, 0))
        ModernButton(bar, text="🔑 Reset Password", command=self.reset_password, pady=6).pack(side="left", padx=(0, 8))
        ModernButton(bar, text="🗑️ Delete User", command=self.delete_user, bg=COLOR_DANGER, pady=6).pack(side="left")
        self.load_data()

    def load_data(self):
        fill_tree(self.tree, [(r["id"], r["username"], r["role"]) for r in self.app.db.list_users()])

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            self.app.show_toast("Select a user first.", "warn")
            return None
        return self.tree.item(sel[0])["values"]

    def delete_user(self):
        u = self._selected()
        if u and messagebox.askyesno("Confirm", "Delete user '{}'?".format(u[1])):
            try:
                self.app.db.delete_user(u[0], self.app.user)
            except ValueError as err:
                return messagebox.showerror("Not Allowed", str(err))
            self.load_data()
            self.app.show_toast("User '{}' deleted.".format(u[1]))

    def reset_password(self):
        u = self._selected()
        if not u:
            return
        new = simpledialog.askstring("Reset Password", "New password for '{}':".format(u[1]), show="•", parent=self)
        if new:
            try:
                self.app.db.reset_password(u[0], new)
                self.app.show_toast("Password updated for '{}'.".format(u[1]))
            except ValueError as err:
                messagebox.showerror("Error", str(err))

    def add_user(self):
        top = tk.Toplevel(self)
        top.title("Register User")
        top.configure(bg=T["surface"])
        top.transient(self.winfo_toplevel())
        top.grab_set()
        tk.Label(top, text="Register New User", font=(FONT_FAMILY, 15, "bold"), bg=T["surface"], fg=T["text"]).pack(pady=(16, 10))
        body = tk.Frame(top, bg=T["surface"])
        body.pack(fill="x", padx=26)
        field_label(body, "Username"); u = styled_entry(body); u.pack(fill="x", ipady=5, pady=(0, 8))
        field_label(body, "Password"); p = PasswordEntry(body); p.pack(fill="x", pady=(0, 8))
        field_label(body, "Confirm Password"); c = PasswordEntry(body); c.pack(fill="x", pady=(0, 8))
        field_label(body, "Role"); r = readonly_combo(body, ROLES, default="staff"); r.pack(fill="x", pady=(0, 8))
        u.focus_set()

        def save():
            try:
                self.app.db.register_user(u.get(), p.get(), r.get(), confirm=c.get())
            except ValueError as err:
                return messagebox.showerror("Error", str(err), parent=top)
            self.load_data()
            top.destroy()
            self.app.show_toast("User '{}' registered.".format(u.get().strip()))

        ModernButton(top, text="SAVE USER", command=save, pady=8).pack(fill="x", padx=26, pady=(12, 18))
        center_dialog(top, self.winfo_toplevel(), min_w=380, min_h=380, on_submit=save)
