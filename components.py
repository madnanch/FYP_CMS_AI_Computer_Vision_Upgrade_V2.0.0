# FILE: components.py
import tkinter as tk
from tkinter import ttk
from config import *

# Automatic hover color map so buttons never flash the wrong color
_HOVER_MAP = {
    COLOR_ACCENT: COLOR_ACCENT_HOVER,
    COLOR_SUCCESS: COLOR_SUCCESS_HOVER,
    COLOR_DANGER: COLOR_DANGER_HOVER,
    COLOR_WARN: COLOR_WARN_HOVER,
    COLOR_SIDEBAR: COLOR_SIDEBAR_HOVER,
    "#0b1120": "#1e293b",
    "#f59e0b": "#d97706",
    "#e2e8f0": "#cbd5e1",
    "#334155": "#475569",
}


class ModernButton(tk.Button):
    """Stylized Button with automatic hover color matching its background."""
    def __init__(self, master, **kwargs):
        bg = kwargs.pop('bg', COLOR_ACCENT)
        fg = kwargs.pop('fg', COLOR_WHITE)
        hover = kwargs.pop('hover', _HOVER_MAP.get(bg, COLOR_ACCENT_HOVER))
        pady = kwargs.pop('pady', 7)
        padx = kwargs.pop('padx', 12)
        font = kwargs.pop('font', FONT_BOLD)
        super().__init__(master, **kwargs)
        self._bg = bg
        self._hover = hover
        self.config(bg=bg, fg=fg, relief="flat", font=font, pady=pady, padx=padx, cursor="hand2",
                    activebackground=hover, activeforeground=fg, bd=0)
        self.bind("<Enter>", lambda e: self.config(bg=self._hover) if str(self["state"]) != "disabled" else None)
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))


class FilterChip(tk.Button):
    """Clickable pill-like toggle chip for one-tap filtering."""
    def __init__(self, parent, text, command, active=False):
        super().__init__(parent, text=text, font=(FONT_FAMILY, 8, "bold"), relief="flat",
                         bd=0, padx=9, pady=3, cursor="hand2", command=command)
        self._active = active
        self.set_active(active)
        self.bind("<Enter>", lambda e: self.config(bg=COLOR_ACCENT_HOVER if self._active else T["chip_hover"]))
        self.bind("<Leave>", lambda e: self.set_active(self._active))

    def set_active(self, active):
        self._active = bool(active)
        if self._active:
            self.config(bg=COLOR_ACCENT, fg=COLOR_WHITE, activebackground=COLOR_ACCENT_HOVER, activeforeground=COLOR_WHITE)
        else:
            self.config(bg=T["chip_bg"], fg=T["chip_fg"], activebackground=T["chip_hover"], activeforeground=T["text"])


class IconBadge(tk.Frame):
    """Tinted square icon badge for KPI cards."""
    def __init__(self, parent, icon, fg, tint_bg, size=30):
        super().__init__(parent, bg=tint_bg, width=size, height=size)
        self.pack_propagate(False)
        lbl = tk.Label(self, text=icon, font=(FONT_FAMILY, 11), bg=tint_bg, fg=fg)
        lbl.place(relx=0.5, rely=0.5, anchor="center")
        self.icon_lbl = lbl


class DonutChart(tk.Frame):
    """Pure-Tkinter Canvas donut chart with center total and color-coded legend."""
    def __init__(self, parent, items, colors, center_label="Total"):
        super().__init__(parent, bg=T["surface"])
        self.items = items  # list of (label, value, subtext)
        self.colors = colors
        self.center_label = center_label

        self.canvas = tk.Canvas(self, width=116, height=116, bg=T["surface"], highlightthickness=0)
        self.canvas.pack(side="left", padx=(0, 12))

        legend = tk.Frame(self, bg=T["surface"])
        legend.pack(side="left", fill="both", expand=True)
        total = sum(v for _, v, _ in items)
        for i, (name, val, sub) in enumerate(items):
            row = tk.Frame(legend, bg=T["surface"])
            row.pack(fill="x", pady=4)
            col = colors[i % len(colors)]
            dot = tk.Frame(row, bg=col, width=10, height=10)
            dot.pack(side="left", padx=(0, 7))
            dot.pack_propagate(False)
            tk.Label(row, text=name, font=FONT_SMALL_BOLD, bg=T["surface"], fg=T["text"]).pack(side="left")
            pct = int(round((val / total) * 100)) if total else 0
            tk.Label(row, text="{} ({}%)".format(val, pct), font=FONT_SMALL, bg=T["surface"], fg=T["text_sec"]).pack(side="right")

        self._draw(total)

    def _draw(self, total):
        c = self.canvas
        c.delete("all")
        pad = 6
        box = (pad, pad, 110, 110)
        if total <= 0:
            c.create_oval(*box, fill=T["grid_line"], outline="")
        else:
            start = 90.0
            non_zero = [(i, v) for i, (_, v, _) in enumerate(self.items) if v > 0]
            if len(non_zero) == 1:
                idx = non_zero[0][0]
                c.create_oval(*box, fill=self.colors[idx % len(self.colors)], outline="")
            else:
                for i, (_, val, _) in enumerate(self.items):
                    if val <= 0:
                        continue
                    extent = -(val / total) * 360.0
                    c.create_arc(*box, start=start, extent=extent,
                                 fill=self.colors[i % len(self.colors)], outline=T["surface"], width=2)
                    start += extent
        # Inner cutout for donut ring
        c.create_oval(28, 28, 88, 88, fill=T["surface"], outline="")
        c.create_text(58, 52, text=str(total), font=(FONT_FAMILY, 13, "bold"), fill=T["text"])
        c.create_text(58, 69, text=self.center_label, font=(FONT_FAMILY, 7), fill=T["text_sec"])


class AnimatedLabel(tk.Label):
    """Label with typewriter effect."""
    def __init__(self, master, text="", delay=50, **kwargs):
        super().__init__(master, text="", **kwargs)
        self.full_text = text
        self.delay = delay
        self._index = 0

    def start_animation(self):
        if not self.winfo_exists():
            return
        self.config(text="")
        self._index = 0
        self._animate()

    def _animate(self):
        if not self.winfo_exists():
            return
        if self._index <= len(self.full_text):
            self.config(text=self.full_text[:self._index])
            self._index += 1
            self.after(self.delay, self._animate)


class PasswordEntry(tk.Frame):
    """Password input with an inline Show / Hide toggle."""
    def __init__(self, parent, **kwargs):
        super().__init__(parent, bg=T["input_bg"], highlightthickness=1,
                         highlightbackground=T["input_border"], highlightcolor=COLOR_ACCENT)
        self._shown = False
        self.entry = tk.Entry(self, font=(FONT_FAMILY, 10), bg=T["input_bg"], fg=T["text"],
                              insertbackground=T["text"], relief="flat", bd=0, show="•", **kwargs)
        self.entry.pack(side="left", fill="both", expand=True, padx=(8, 4), ipady=6)
        self._btn = tk.Button(self, text="Show", font=(FONT_FAMILY, 8, "bold"), bg=T["input_bg"],
                              fg=T["text_sec"], relief="flat", bd=0, cursor="hand2", padx=8,
                              activebackground=T["input_bg"], activeforeground=COLOR_ACCENT,
                              command=self._toggle)
        self._btn.pack(side="right", fill="y")

    def _toggle(self):
        self._shown = not self._shown
        self.entry.config(show="" if self._shown else "•")
        self._btn.config(text="Hide" if self._shown else "Show")

    def get(self):
        return self.entry.get()

    def delete(self, first, last=None):
        return self.entry.delete(first, last)

    def insert(self, index, string):
        return self.entry.insert(index, string)

    def focus_set(self):
        return self.entry.focus_set()

    def bind(self, sequence=None, func=None, add=None):
        return self.entry.bind(sequence, func, add)


def create_card_frame(parent, padding=16):
    """Creates a theme-aware card with a subtle border."""
    card = tk.Frame(parent, bg=T["surface"], padx=padding, pady=padding)
    card.config(highlightbackground=T["border"], highlightthickness=1)
    return card


def field_label(parent, text, bg=None):
    lbl = tk.Label(parent, text=text, font=FONT_SMALL_BOLD, fg=T["text_sec"], bg=bg or T["surface"])
    lbl.pack(anchor="w", pady=(0, 3))
    return lbl


def styled_entry(parent, show=None, state="normal"):
    return tk.Entry(parent, font=(FONT_FAMILY, 10), bg=T["input_bg"], fg=T["text"],
                    insertbackground=T["text"], relief="flat", highlightthickness=1,
                    highlightbackground=T["input_border"], highlightcolor=COLOR_ACCENT, show=show,
                    disabledbackground=T["chip_bg"], disabledforeground=T["text_sec"], state=state)


def readonly_combo(parent, values, default=None, width=None):
    cb = ttk.Combobox(parent, values=values, state="readonly", font=FONT_NORMAL)
    if width:
        cb.config(width=width)
    if default is not None:
        cb.set(default)
    elif values:
        cb.set(values[0])
    return cb


def center_dialog(dialog, parent, min_w=400, min_h=300, on_submit=None):
    """Centers a Toplevel over its parent, sized cleanly to its content, with Esc/Return bindings."""
    dialog.update_idletasks()
    w = max(min_w, dialog.winfo_reqwidth() + 24)
    h = max(min_h, dialog.winfo_reqheight() + 20)
    px, py = parent.winfo_rootx(), parent.winfo_rooty()
    pw, ph = parent.winfo_width(), parent.winfo_height()
    x = max(20, px + (pw - w) // 2)
    y = max(20, py + (ph - h) // 2)
    dialog.geometry("{}x{}+{}+{}".format(w, h, x, y))
    dialog.minsize(min_w, min_h)
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    if on_submit:
        dialog.bind("<Return>", lambda e: on_submit())


def make_tree(parent, columns, widths=None, anchors=None, height=8, hscroll=True):
    """Treeview with vertical + optional horizontal scrollbar, zebra rows, and ▲/▼ sort headers."""
    frame = tk.Frame(parent, bg=T["surface"])
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)

    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree._orig_headings = {c: c for c in columns}
    tree._sort_state = (None, False)

    for i, c in enumerate(columns):
        tree.heading(c, text=c, command=lambda col=c: _sort_tree(tree, col))
        w = widths[i] if widths else 90
        a = anchors[i] if anchors else "center"
        minw = min(w, 45)
        tree.column(c, width=w, minwidth=minw, anchor=a, stretch=True)

    tree.tag_configure('odd', background=T["tree_odd"], foreground=T["text"])
    tree.tag_configure('even', background=T["tree_even"], foreground=T["text"])
    tree.tag_configure('low', background=T["tree_low"], foreground=T["text"])

    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    if hscroll:
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(xscrollcommand=hsb.set)
        hsb.grid(row=1, column=0, sticky="ew")
    return frame, tree


def _sort_key(v):
    s = str(v).replace(",", "").replace(CURRENCY, "").strip()
    try:
        return (0, float(s))
    except ValueError:
        return (1, s.lower())


def _sort_tree(tree, col):
    prev_col, prev_rev = getattr(tree, "_sort_state", (None, False))
    reverse = (not prev_rev) if prev_col == col else False
    tree._sort_state = (col, reverse)

    rows = [(_sort_key(tree.set(k, col)), k) for k in tree.get_children("")]
    rows.sort(reverse=reverse)
    for i, (_, k) in enumerate(rows):
        tree.move(k, "", i)

    arrow = " ▼" if reverse else " ▲"
    for c, label in tree._orig_headings.items():
        tree.heading(c, text=(label + arrow) if c == col else label)


def fill_tree(tree, rows, low_index=None, empty_label=None, empty_text="No matching items found."):
    """Clears and fills a tree with zebra striping; optionally toggles an empty-state label."""
    tree.delete(*tree.get_children())
    for i, r in enumerate(rows):
        tag = 'even' if i % 2 == 0 else 'odd'
        if low_index is not None:
            try:
                if int(r[low_index]) <= LOW_STOCK_LIMIT:
                    tag = 'low'
            except (TypeError, ValueError):
                pass
        tree.insert("", "end", values=list(r), tags=(tag,))
    if empty_label is not None:
        if rows:
            empty_label.place_forget()
        else:
            empty_label.config(text=empty_text)
            empty_label.place(relx=0.5, rely=0.55, anchor="center")
