# FILE: main.py
import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys

# Enable sharp rendering on high-DPI Windows screens (standard library ctypes)
if sys.platform.startswith("win"):
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

from config import *
from logger import get_logger, install_exception_hook
from database import DBManager
from components import AnimatedLabel, ModernButton, PasswordEntry, field_label, styled_entry, readonly_combo
from panels import (DashboardPanel, InventoryPanel, SalesPanel, ReportsPanel,
                    SettingsPanel, PurchasePanel, UserManagementPanel)

log = get_logger("main")

# Which roles may open which page (enforced in nav())
PAGE_ACCESS = {
    "dash": ("admin", "staff"),
    "sales": ("admin", "staff"),
    "inv": ("admin",),
    "buy": ("admin",),
    "rep": ("admin",),
    "users": ("admin",),
    "set": ("admin",),
}

PAGES = {
    "dash": DashboardPanel, "sales": SalesPanel, "inv": InventoryPanel, "buy": PurchasePanel,
    "rep": ReportsPanel, "users": UserManagementPanel, "set": SettingsPanel,
}

PAGE_TITLES = {
    "dash": "Dashboard", "sales": "New Sale (POS)", "inv": "Inventory",
    "buy": "Stock Entry", "rep": "Reports", "users": "User Management", "set": "Settings",
}


class ClothesApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = DBManager()
        self.user = None
        self.role = None
        self.active_page = None
        self.nav_btns = {}
        self._logo = None
        self._icon = None
        self._sidebar_title = None
        self._toast_lbl = None
        self._toast_after = None

        self.title(self.shop_name() + " — Clothes Management System")
        try:
            self._icon = tk.PhotoImage(file=DEFAULT_LOGO)
            self.iconphoto(True, self._icon)
        except tk.TclError:
            pass
        self.geometry("1280x800")
        self.minsize(1100, 700)
        try:
            self.state("zoomed")
        except tk.TclError:
            pass

        for d in (RECEIPT_DIR, REPORT_DIR, IMAGE_DIR, MODEL_DIR, BACKUP_DIR, LOG_DIR):
            if not os.path.exists(d):
                os.makedirs(d, exist_ok=True)
        self.vision = None
        self._ensure_daily_backup()

        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.apply_ttk_theme()

        self.container = tk.Frame(self, bg=T["bg"])
        self.container.pack(fill="both", expand=True)

        self.show_login()

    # --------------------------------------------------------------- theme
    def apply_ttk_theme(self):
        self.configure(bg=T["bg"])
        self.style.configure("Treeview", background=T["surface"], foreground=T["text"], rowheight=32,
                             fieldbackground=T["surface"], font=FONT_NORMAL, borderwidth=0)
        self.style.configure("Treeview.Heading", background=T["tree_head"], foreground=T["text"],
                             font=FONT_BOLD, padding=(8, 8), relief="flat")
        self.style.map("Treeview", background=[('selected', COLOR_ACCENT)], foreground=[('selected', COLOR_WHITE)])
        self.style.map("Treeview.Heading", background=[('active', T["chip_hover"])])
        self.style.configure("TCheckbutton", background=T["surface"], foreground=T["text"], font=FONT_NORMAL)
        self.style.configure("TCombobox", fieldbackground=T["input_bg"], background=T["chip_bg"],
                             foreground=T["text"], arrowcolor=T["text"], padding=4)
        self.style.map("TCombobox", fieldbackground=[('readonly', T["input_bg"]), ('disabled', T["chip_bg"])],
                       foreground=[('readonly', T["text"]), ('disabled', T["text_sec"])])

    def toggle_theme(self):
        new_mode = "dark" if get_theme() == "light" else "light"
        set_theme(new_mode)
        self.apply_ttk_theme()
        self.container.config(bg=T["bg"])
        if self.user:
            page = self.active_page or "dash"
            self.load_dashboard(initial_page=page)
            self.show_toast("Switched to {} mode.".format(new_mode.title()))
        else:
            self.show_login()

    # ------------------------------------------------------------- helpers
    def get_vision(self):
        """Lazy-loads the offline VisionPipeline so app startup stays instant."""
        if self.vision is None:
            from vision.pipeline import VisionPipeline
            self.vision = VisionPipeline(self.db)
        return self.vision

    def _ensure_daily_backup(self):
        try:
            import datetime as _dt
            today_prefix = "clothes_system_" + _dt.date.today().strftime("%Y%m%d")
            existing = [f for f in os.listdir(BACKUP_DIR) if f.startswith(today_prefix) and f.endswith(".db")]
            if not existing and os.path.exists(self.db.db_path):
                path = self.db.create_backup()
                log.info("Daily automatic database backup created: %s", path)
        except Exception as err:
            log.warning("Daily backup skipped: %s", err)

    def shop_name(self):
        return self.db.get_shop_info().get("name") or DEFAULT_SHOP_NAME

    def refresh_shop_title(self):
        """Updates shop name in window title & sidebar without rebuilding the UI."""
        name = self.shop_name()
        if self._sidebar_title and self._sidebar_title.winfo_exists():
            self._sidebar_title.config(text=name)
        suffix = PAGE_TITLES.get(self.active_page, "Clothes Management System")
        self.title("{} — {}".format(name, suffix))

    def show_toast(self, message, kind="success", duration=3500):
        """Non-blocking status notification at top-right of the content area."""
        if not self._toast_lbl or not self._toast_lbl.winfo_exists():
            return
        if self._toast_after:
            try:
                self.after_cancel(self._toast_after)
            except Exception:
                pass
        bg = COLOR_SUCCESS if kind == "success" else (COLOR_WARN if kind == "warn" else COLOR_DANGER)
        self._toast_lbl.config(text="  {}  ".format(message), bg=bg, fg=COLOR_WHITE)
        self._toast_lbl.place(relx=0.98, rely=0.02, anchor="ne")
        self._toast_lbl.lift()
        self._toast_after = self.after(duration, self._hide_toast)

    def _hide_toast(self):
        if self._toast_lbl and self._toast_lbl.winfo_exists():
            self._toast_lbl.place_forget()
        self._toast_after = None

    def _clear(self):
        self.unbind('<Return>')
        self.unbind('<Control-f>')
        self.unbind('<Control-F>')
        self._sidebar_title = None
        self._toast_lbl = None
        for w in self.container.winfo_children():
            w.destroy()

    def _brand_side(self):
        left = tk.Frame(self.container, bg=T["sidebar"])
        left.place(relx=0, rely=0, relwidth=0.48, relheight=1)
        brand = tk.Frame(left, bg=T["sidebar"])
        brand.place(relx=0.5, rely=0.5, anchor="center")
        try:
            self._logo = tk.PhotoImage(file=DEFAULT_LOGO)
            tk.Label(brand, image=self._logo, bg=T["sidebar"]).pack(pady=(0, 18))
        except tk.TclError:
            tk.Label(brand, text="👗", font=(FONT_FAMILY, 72), bg=T["sidebar"], fg=COLOR_WHITE).pack(pady=(0, 18))

        title = AnimatedLabel(brand, text=self.shop_name().upper(), font=(FONT_FAMILY, 30, "bold"),
                              fg=COLOR_WHITE, bg=T["sidebar"], delay=80)
        title.pack()
        sub = AnimatedLabel(brand, text="CLOTHES MANAGEMENT SYSTEM", font=(FONT_FAMILY, 13, "bold"),
                            fg="#94a3b8", bg=T["sidebar"], delay=45)
        sub.pack(pady=(4, 0))
        tk.Label(brand, text="Inventory • Sales • Purchases • Reports", font=(FONT_FAMILY, 10),
                 fg="#64748b", bg=T["sidebar"]).pack(pady=(24, 0))
        self.after(250, title.start_animation)
        self.after(1000, sub.start_animation)

    def _form_side(self):
        right = tk.Frame(self.container, bg=T["surface"])
        right.place(relx=0.48, rely=0, relwidth=0.52, relheight=1)
        box = tk.Frame(right, bg=T["surface"], padx=36)
        box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.86)
        return box

    # --------------------------------------------------------------- login
    def show_login(self):
        self.user, self.role, self.active_page = None, None, None
        self._clear()
        self.title("{} — Sign In".format(self.shop_name()))
        if not self.db.admin_exists():
            return self.show_register(first_run=True)

        self._brand_side()
        box = self._form_side()

        tk.Label(box, text="Welcome Back!", font=(FONT_FAMILY, 24, "bold"), fg=T["text"], bg=T["surface"]).pack(anchor="w")
        tk.Label(box, text="Sign in to your account", font=(FONT_FAMILY, 10), fg=T["text_sec"], bg=T["surface"]).pack(anchor="w", pady=(4, 28))

        field_label(box, "USERNAME")
        u_entry = styled_entry(box)
        u_entry.pack(fill="x", ipady=8, pady=(0, 16))
        field_label(box, "PASSWORD")
        p_entry = PasswordEntry(box)
        p_entry.pack(fill="x", pady=(0, 24))
        u_entry.focus_set()

        def login(event=None):
            role = self.db.authenticate(u_entry.get(), p_entry.get())
            if role:
                self.user = u_entry.get().strip()
                self.role = role
                self.load_dashboard()
            else:
                p_entry.delete(0, "end")
                p_entry.focus_set()
                messagebox.showerror("Access Denied", "Invalid username or password.")

        u_entry.bind('<Return>', lambda e: p_entry.focus_set())
        p_entry.bind('<Return>', login)

        ModernButton(box, text="SIGN IN", command=login, bg=COLOR_ACCENT, pady=9).pack(fill="x")

        reg = tk.Frame(box, bg=T["surface"])
        reg.pack(pady=18)
        tk.Label(reg, text="Need an account?", font=FONT_NORMAL, fg=T["text_sec"], bg=T["surface"]).pack(side="left")
        link = tk.Label(reg, text="Register here", font=(FONT_FAMILY, 10, "bold underline"), fg=COLOR_ACCENT,
                        bg=T["surface"], cursor="hand2")
        link.pack(side="left", padx=6)
        link.bind("<Button-1>", lambda e: self.show_register(first_run=False))

    # ------------------------------------------------------------ register
    def show_register(self, first_run=False):
        self._clear()
        self.title("{} — Register".format(self.shop_name()))
        self._brand_side()
        box = self._form_side()

        title = "Create Admin Account" if first_run else "Register New User"
        sub = ("First-time setup: register the shop owner as System Admin" if first_run
               else "An administrator must authorize new registrations")
        tk.Label(box, text=title, font=(FONT_FAMILY, 22, "bold"), fg=T["text"], bg=T["surface"]).pack(anchor="w")
        tk.Label(box, text=sub, font=FONT_SMALL, fg=T["text_sec"], bg=T["surface"],
                 wraplength=380, justify="left").pack(anchor="w", pady=(4, 16))

        field_label(box, "USERNAME")
        u = styled_entry(box); u.pack(fill="x", ipady=6, pady=(0, 8))
        field_label(box, "PASSWORD")
        p = PasswordEntry(box); p.pack(fill="x", pady=(0, 8))
        field_label(box, "CONFIRM PASSWORD")
        c = PasswordEntry(box); c.pack(fill="x", pady=(0, 8))

        role_cb = None
        a_user = a_pass = None
        if not first_run:
            field_label(box, "ROLE")
            role_cb = readonly_combo(box, ROLES, default="staff")
            role_cb.pack(fill="x", pady=(0, 10))
            auth = tk.LabelFrame(box, text=" Admin Authorization ", bg=T["surface"], fg=T["text_sec"],
                                 font=FONT_SMALL_BOLD, padx=10, pady=8)
            auth.pack(fill="x", pady=(0, 12))
            tk.Label(auth, text="Admin username", bg=T["surface"], fg=T["text_sec"], font=(FONT_FAMILY, 8)).grid(row=0, column=0, sticky="w")
            tk.Label(auth, text="Admin password", bg=T["surface"], fg=T["text_sec"], font=(FONT_FAMILY, 8)).grid(row=0, column=1, sticky="w", padx=(10, 0))
            a_user = styled_entry(auth); a_user.grid(row=1, column=0, sticky="ew", ipady=4)
            a_pass = PasswordEntry(auth); a_pass.grid(row=1, column=1, sticky="ew", padx=(10, 0))
            auth.columnconfigure(0, weight=1); auth.columnconfigure(1, weight=1)
        u.focus_set()

        def register(event=None):
            try:
                if first_run:
                    role = "admin"
                else:
                    if self.db.authenticate(a_user.get(), a_pass.get()) != "admin":
                        raise ValueError("Admin authorization failed. Only an admin can register new users.")
                    role = role_cb.get()
                self.db.register_user(u.get(), p.get(), role, confirm=c.get())
            except ValueError as err:
                return messagebox.showerror("Registration Failed", str(err))
            messagebox.showinfo("Registered", "User '{}' registered as {}.\nPlease sign in.".format(u.get().strip(), role))
            self.show_login()

        u.bind('<Return>', lambda e: p.focus_set())
        p.bind('<Return>', lambda e: c.focus_set())
        if first_run:
            c.bind('<Return>', register)
        else:
            c.bind('<Return>', lambda e: a_user.focus_set())
            a_user.bind('<Return>', lambda e: a_pass.focus_set())
            a_pass.bind('<Return>', register)

        ModernButton(box, text="REGISTER", command=register, pady=8).pack(fill="x", pady=(4, 0))
        if not first_run:
            back = tk.Label(box, text="← Back to Sign In", font=(FONT_FAMILY, 10, "bold"), fg=COLOR_ACCENT,
                            bg=T["surface"], cursor="hand2")
            back.pack(pady=12)
            back.bind("<Button-1>", lambda e: self.show_login())

    # ----------------------------------------------------------- dashboard
    def load_dashboard(self, initial_page="dash"):
        self._clear()

        sidebar = tk.Frame(self.container, bg=T["sidebar"], width=230)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        self._sidebar_title = tk.Label(sidebar, text=self.shop_name(), font=(FONT_FAMILY, 16, "bold"),
                                       bg=T["sidebar"], fg=COLOR_WHITE, wraplength=195, justify="left")
        self._sidebar_title.pack(pady=(24, 3), padx=18, anchor="w")
        user_badge = (self.role.title() if self.user.lower() == self.role.lower()
                      else "{} • {}".format(self.user, self.role.title()))
        tk.Label(sidebar, text=user_badge, font=FONT_SMALL,
                 bg=T["sidebar"], fg=T["sidebar_muted"]).pack(padx=18, anchor="w", pady=(0, 16))

        self.nav_btns = {}
        menu = [
            ("dash", "Dashboard", "📊"),
            ("sales", "New Sale", "🛒"),
            ("inv", "Inventory", "📦"),
            ("buy", "Stock Entry", "🚚"),
            ("rep", "Reports", "📈"),
            ("users", "Users", "👥"),
            ("set", "Settings", "⚙"),
        ]
        for key, text, icon in menu:
            if self.can_access(key):
                self.nav_btns[key] = self.create_nav_btn(sidebar, text, lambda k=key: self.nav(k), icon, key)

        tk.Frame(sidebar, bg=T["sidebar"]).pack(expand=True)
        # Theme toggle & Logout in sidebar footer
        mode_lbl = "Light Mode" if get_theme() == "dark" else "Dark Mode"
        mode_ico = "☀" if get_theme() == "dark" else "🌙"
        self.create_nav_btn(sidebar, mode_lbl, self.toggle_theme, mode_ico)
        self.create_nav_btn(sidebar, "Logout", self.logout, "🚪").pack_configure(pady=(0, 14))

        self.content = tk.Frame(self.container, bg=T["bg"])
        self.content.pack(side="right", fill="both", expand=True)

        self._toast_lbl = tk.Label(self.content, text="", font=FONT_BOLD, padx=14, pady=8, relief="flat")
        self.nav(initial_page if self.can_access(initial_page) else "dash")

    def can_access(self, page):
        return self.role in PAGE_ACCESS.get(page, ())

    def logout(self):
        if messagebox.askyesno("Logout", "Do you want to log out?"):
            self.show_login()

    def create_nav_btn(self, parent, text, cmd, icon, page_key=None):
        """Sidebar item with 4px active accent indicator and fixed-width icon column."""
        row = tk.Frame(parent, bg=T["sidebar"], cursor="hand2")
        row.pack(fill="x", pady=1)

        bar = tk.Frame(row, bg=T["sidebar"], width=4)
        bar.pack(side="left", fill="y")
        inner = tk.Frame(row, bg=T["sidebar"], padx=12, pady=8, cursor="hand2")
        inner.pack(side="left", fill="both", expand=True)

        ico = tk.Label(inner, text=icon, font=(FONT_FAMILY, 11), bg=T["sidebar"], fg=T["sidebar_text"],
                       width=3, anchor="center", cursor="hand2")
        ico.pack(side="left")
        lbl = tk.Label(inner, text=text, font=(FONT_FAMILY, 10, "bold"), bg=T["sidebar"], fg=T["sidebar_text"],
                       anchor="w", cursor="hand2")
        lbl.pack(side="left", fill="x", expand=True, padx=(4, 0))
        parts = (row, inner, ico, lbl)

        def paint(bg, fg, active=False):
            for w in parts:
                w.config(bg=bg)
            ico.config(fg=fg)
            lbl.config(fg=fg)
            bar.config(bg="#2dd4bf" if active else bg)

        row._paint = paint

        def on_enter(e):
            if page_key != self.active_page:
                paint(T["sidebar_hover"], COLOR_WHITE, active=False)

        def on_leave(e):
            if page_key != self.active_page:
                paint(T["sidebar"], T["sidebar_text"], active=False)

        for w in parts + (bar,):
            w.bind("<Button-1>", lambda e: cmd())
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
        return row

    def nav(self, page, **kwargs):
        """Switch panels (role-checked). Optional kwargs are forwarded to the panel."""
        if not self.can_access(page):
            return messagebox.showwarning("Access Denied", "You do not have permission to open this section.")
        self.active_page = page
        self.refresh_shop_title()
        self.unbind('<Control-f>')
        self.unbind('<Control-F>')

        for p, item in self.nav_btns.items():
            is_act = (p == page)
            item._paint(COLOR_ACCENT if is_act else T["sidebar"],
                        COLOR_WHITE if is_act else T["sidebar_text"], active=is_act)
        for w in self.content.winfo_children():
            if w is not self._toast_lbl:
                w.destroy()

        wrapper = tk.Frame(self.content, bg=T["bg"])
        wrapper.pack(fill="both", expand=True, padx=18, pady=18)
        panel = PAGES[page](wrapper, self, **kwargs)
        panel.pack(fill="both", expand=True)

        if hasattr(panel, "search") and hasattr(panel.search, "entry"):
            self.bind('<Control-f>', lambda e, p=panel: p.search.entry.focus_set())
            self.bind('<Control-F>', lambda e, p=panel: p.search.entry.focus_set())


if __name__ == "__main__":
    install_exception_hook()
    log.info("Starting Dolmen Clothes CMS")
    app = ClothesApp()
    app.mainloop()
