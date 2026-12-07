# FILE: config.py
import os
import sys

# Resolve paths relative to the application folder (works for script and PyInstaller exe)
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_NAME = os.path.join(BASE_DIR, "clothes_system.db")
RECEIPT_DIR = os.path.join(BASE_DIR, "receipts")
REPORT_DIR = os.path.join(BASE_DIR, "reports")
IMAGE_DIR = os.path.join(BASE_DIR, "item_images")
MODEL_DIR = os.path.join(BASE_DIR, "models")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DEFAULT_SHOP_NAME = "Dolmen Clothes"
ASSET_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
DEFAULT_LOGO = os.path.join(ASSET_DIR, "logo_small.png")

# --- BUSINESS CONSTANTS ---
CATEGORIES = ["Men", "Women", "Kids"]
SEASONS = ["Summer", "Winter", "All Season"]
APPAREL_TYPES = [
    "Shirt", "T-Shirt", "Kurta", "Jacket", "Jeans",
    "Trousers", "Dress", "Sweater", "Hoodie", "Shalwar Kameez", "Other",
]
ROLES = ["admin", "staff"]
LOW_STOCK_LIMIT = 5
CURRENCY = "Rs."

# --- COMPUTER VISION & PRODUCTION CONSTANTS ---
CBIR_TOP_K = 5
CBIR_MODEL_DEFAULT = "fashion-clip"   # "fashion-clip" | "resnet50" | "histogram-fallback"
YOLO_CONF_THRESHOLD = 0.45
DEFECT_CONF_THRESHOLD = 0.40
AUTO_BACKUP_KEEP = 14

# --- DUAL THEME PALETTE (LIGHT & DARK) ---
THEMES = {
    "light": {
        "name": "light",
        "sidebar": "#1e293b",
        "sidebar_hover": "#334155",
        "sidebar_text": "#e2e8f0",
        "sidebar_muted": "#94a3b8",
        "bg": "#f1f5f9",
        "surface": "#ffffff",
        "surface_alt": "#f8fafc",
        "border": "#cbd5e1",
        "input_bg": "#f8fafc",
        "input_border": "#cbd5e1",
        "text": "#0f172a",
        "text_sec": "#64748b",
        "tree_odd": "#f8fafc",
        "tree_even": "#ffffff",
        "tree_low": "#fee2e2",
        "tree_head": "#e2e8f0",
        "chip_bg": "#e2e8f0",
        "chip_fg": "#334155",
        "chip_hover": "#cbd5e1",
        "grid_line": "#e2e8f0",
        "tint_teal": "#ccfbf1",
        "tint_green": "#d1fae5",
        "tint_purple": "#ede9fe",
        "tint_red": "#fee2e2",
        "cal_hover": "#e2e8f0",
        "cal_week": "#ccfbf1",
    },
    "dark": {
        "name": "dark",
        "sidebar": "#0b1120",
        "sidebar_hover": "#1e293b",
        "sidebar_text": "#e2e8f0",
        "sidebar_muted": "#64748b",
        "bg": "#0f172a",
        "surface": "#1e293b",
        "surface_alt": "#162032",
        "border": "#334155",
        "input_bg": "#0f172a",
        "input_border": "#334155",
        "text": "#f1f5f9",
        "text_sec": "#94a3b8",
        "tree_odd": "#162032",
        "tree_even": "#1e293b",
        "tree_low": "#451a1a",
        "tree_head": "#0f172a",
        "chip_bg": "#334155",
        "chip_fg": "#e2e8f0",
        "chip_hover": "#475569",
        "grid_line": "#334155",
        "tint_teal": "#134e4a",
        "tint_green": "#064e3b",
        "tint_purple": "#4c1d95",
        "tint_red": "#7f1d1d",
        "cal_hover": "#334155",
        "cal_week": "#134e4a",
    },
}

# Active theme dict (mutated in-place by set_theme so every module sees live colors)
T = dict(THEMES["light"])


def set_theme(mode):
    if mode not in THEMES:
        mode = "light"
    T.clear()
    T.update(THEMES[mode])
    return T


def get_theme():
    return T["name"]


# --- ACCENT & SEMANTIC CONSTANTS ---
COLOR_SIDEBAR = "#1e293b"
COLOR_SIDEBAR_HOVER = "#334155"
COLOR_BG = "#f1f5f9"
COLOR_WHITE = "#ffffff"
COLOR_BORDER = "#cbd5e1"
COLOR_INPUT_BG = "#f8fafc"
COLOR_INPUT_BORDER = "#e2e8f0"

COLOR_ACCENT = "#0f766e"        # Teal 700
COLOR_ACCENT_HOVER = "#0d9488"  # Teal 600
COLOR_SUCCESS = "#059669"       # Emerald 600
COLOR_SUCCESS_HOVER = "#047857" # Emerald 700
COLOR_DANGER = "#dc2626"        # Red 600
COLOR_DANGER_HOVER = "#b91c1c"  # Red 700
COLOR_WARN = "#d97706"          # Amber 600
COLOR_WARN_HOVER = "#b45309"    # Amber 700
COLOR_PURPLE = "#7c3aed"        # Violet 600

COLOR_TEXT_MAIN = "#0f172a"
COLOR_TEXT_SEC = "#64748b"

# Native Typography (Segoe UI on Windows, clean fallback elsewhere)
FONT_FAMILY = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"
FONT_MONO = "Consolas" if sys.platform.startswith("win") else "Courier"

FONT_HEADER = (FONT_FAMILY, 20, "bold")
FONT_TITLE = (FONT_FAMILY, 13, "bold")
FONT_NORMAL = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_SMALL = (FONT_FAMILY, 9)
FONT_SMALL_BOLD = (FONT_FAMILY, 9, "bold")
