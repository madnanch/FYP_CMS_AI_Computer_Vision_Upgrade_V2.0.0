# FILE: reports.py
"""
Report generation, export and printing.

Date ranges are computed with Python's built-in `calendar` module
(daily / weekly / monthly / yearly / custom).
"""
import calendar
import datetime
import os
from config import REPORT_DIR, CURRENCY

REPORT_TYPES = ["Daily", "Weekly", "Monthly", "Yearly", "Custom"]
SECTIONS = ["All", "Stock", "Sales", "Purchases", "Profit"]
WIDTH = 64


def period_range(kind, year, month=1, day=1, custom_start=None, custom_end=None):
    """Returns (start_date, end_date) as datetime.date objects (inclusive)."""
    year, month, day = int(year), int(month), int(day)
    # Clamp day to a valid value for the chosen month
    last_day = calendar.monthrange(year, month)[1]
    day = max(1, min(day, last_day))

    if kind == "Daily":
        d = datetime.date(year, month, day)
        return d, d
    if kind == "Weekly":
        # Monday..Sunday of the week containing the selected date
        weekday = calendar.weekday(year, month, day)  # Monday == 0
        start = datetime.date(year, month, day) - datetime.timedelta(days=weekday)
        return start, start + datetime.timedelta(days=6)
    if kind == "Monthly":
        return datetime.date(year, month, 1), datetime.date(year, month, last_day)
    if kind == "Yearly":
        return datetime.date(year, 1, 1), datetime.date(year, 12, 31)
    if kind == "Custom":
        if not custom_start or not custom_end:
            raise ValueError("Custom reports need a start and end date.")
        if custom_start > custom_end:
            raise ValueError("Start date must be before end date.")
        return custom_start, custom_end
    raise ValueError("Unknown report type: {}".format(kind))


def period_label(kind, start, end):
    if kind == "Daily":
        return "{} ({})".format(start.strftime("%d %B %Y"), calendar.day_name[start.weekday()])
    if kind == "Weekly":
        return "Week {} : {} to {}".format(start.isocalendar()[1], start.strftime("%d %b %Y"), end.strftime("%d %b %Y"))
    if kind == "Monthly":
        return "{} {}".format(calendar.month_name[start.month], start.year)
    if kind == "Yearly":
        return "Year {}".format(start.year)
    return "{} to {}".format(start.strftime("%d %b %Y"), end.strftime("%d %b %Y"))


def money(v):
    return "{} {:,.2f}".format(CURRENCY, v or 0)


def _line(ch="="):
    return ch * WIDTH


def _row(label, value):
    return "  {:<34}{:>28}".format(label, value)


def build_report(data, kind, start, end, section="All", shop=None, user=None):
    """Builds a plain-text report (printable) from DBManager.report_data()."""
    shop = shop or {}
    out = []
    out.append(_line())
    out.append((shop.get("name") or "").upper().center(WIDTH))
    if shop.get("address") or shop.get("phone"):
        out.append("{}  |  {}".format(shop.get("address", ""), shop.get("phone", "")).center(WIDTH))
    out.append(_line())
    out.append("{} REPORT{}".format(kind.upper(), "" if section == "All" else " - " + section.upper()).center(WIDTH))
    out.append("Period: {}".format(period_label(kind, start, end)).center(WIDTH))
    out.append("Generated: {}{}".format(datetime.datetime.now().strftime("%d %b %Y %H:%M"),
                                        "  by " + user if user else "").center(WIDTH))
    out.append(_line())

    show = lambda s: section in ("All", s)

    if show("Stock"):
        out.append("")
        out.append("STOCK REPORT (current)")
        out.append(_line("-"))
        out.append(_row("Total Available Stock", "{:,} items".format(data["stock_qty"])))
        out.append(_row("Active Products", "{:,}".format(data["product_count"])))
        out.append(_row("Stock Value (at cost)", money(data["stock_value_cost"])))
        out.append(_row("Stock Value (at sale price)", money(data["stock_value_sale"])))
        out.append("")
        out.append("  {:<14}{:<16}{:>14}{:>16}".format("Category", "Season", "Products", "Quantity"))
        out.append("  " + "-" * (WIDTH - 2))
        for g in data["stock_groups"]:
            out.append("  {:<14}{:<16}{:>14}{:>16}".format(g["category"] or "-", g["season"] or "-", g["products"], g["qty"]))
        if data["low_stock"]:
            out.append("")
            out.append("  Low Stock Items:")
            for it in data["low_stock"]:
                out.append("   #{:<5}{:<34}{:>6} left".format(it["id"], it["name"][:33], it["stock"]))

    if show("Sales"):
        out.append("")
        out.append("SALES REPORT")
        out.append(_line("-"))
        out.append(_row("Total Transactions (receipts)", "{:,}".format(data["transactions"])))
        out.append(_row("Total Sold Items", "{:,} items".format(data["sold_qty"])))
        out.append(_row("Total Revenue", money(data["revenue"])))
        if data["sold_items"]:
            out.append("")
            out.append("  {:<32}{:>8}{:>22}".format("Item", "Qty", "Revenue"))
            out.append("  " + "-" * (WIDTH - 2))
            for it in data["sold_items"]:
                out.append("  {:<32}{:>8}{:>22}".format(it["name"][:31], it["qty"], money(it["revenue"])))

    if show("Purchases"):
        out.append("")
        out.append("PURCHASE REPORT")
        out.append(_line("-"))
        out.append(_row("Purchase Entries", "{:,}".format(data["purchase_count"])))
        out.append(_row("Total Purchased Items", "{:,} items".format(data["purchased_qty"])))
        out.append(_row("Total Purchase Cost", money(data["purchase_cost"])))
        if data["purchased_items"]:
            out.append("")
            out.append("  {:<32}{:>8}{:>22}".format("Item", "Qty", "Cost"))
            out.append("  " + "-" * (WIDTH - 2))
            for it in data["purchased_items"]:
                out.append("  {:<32}{:>8}{:>22}".format(it["name"][:31], it["qty"], money(it["cost"])))

    if show("Profit"):
        out.append("")
        out.append("PROFIT REPORT")
        out.append(_line("-"))
        margin = (data["profit"] / data["revenue"] * 100) if data["revenue"] else 0
        out.append(_row("Revenue", money(data["revenue"])))
        out.append(_row("Cost of Goods Sold", money(data["cost_of_sales"])))
        out.append(_row("Net Profit", money(data["profit"])))
        out.append(_row("Profit Margin", "{:.1f} %".format(margin)))
        if data["sold_items"]:
            out.append("")
            out.append("  {:<32}{:>8}{:>22}".format("Item", "Qty", "Profit"))
            out.append("  " + "-" * (WIDTH - 2))
            for it in sorted(data["sold_items"], key=lambda x: x["profit"] or 0, reverse=True):
                out.append("  {:<32}{:>8}{:>22}".format(it["name"][:31], it["qty"], money(it["profit"])))

    out.append("")
    out.append(_line())
    out.append("End of Report".center(WIDTH))
    out.append(_line())
    return "\n".join(out)


def _filename(kind, start, ext):
    if not os.path.exists(REPORT_DIR):
        os.makedirs(REPORT_DIR)
    stamp = datetime.datetime.now().strftime("%H%M%S")
    return os.path.join(REPORT_DIR, "{}_report_{}_{}.{}".format(kind.lower(), start.strftime("%Y%m%d"), stamp, ext))


def export_txt(text, kind, start):
    path = _filename(kind, start, "txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def export_pdf(text, kind, start):
    """Optional PDF export (needs `fpdf`). Returns path or None if fpdf is missing."""
    try:
        from fpdf import FPDF
    except ImportError:
        return None
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", size=9)
    for line in text.split("\n"):
        pdf.cell(0, 4.5, line.encode("latin-1", "replace").decode("latin-1"), ln=True)
    path = _filename(kind, start, "pdf")
    pdf.output(path)
    return path


def print_file(path):
    """Sends a file to the default Windows printer (standard library only)."""
    if hasattr(os, "startfile"):
        os.startfile(path, "print")
    else:
        raise OSError("Printing is only supported on Windows.")


def open_file(path):
    if hasattr(os, "startfile"):
        os.startfile(path)


# ------------------------------------------------------------------ receipts
def build_receipt_text(receipt, shop):
    w = 44
    out = [
        "=" * w,
        (shop.get("name") or "").upper().center(w),
    ]
    if shop.get("address"):
        out.append(shop["address"].center(w))
    if shop.get("phone"):
        out.append("Ph: {}".format(shop["phone"]).center(w))
    out += [
        "=" * w,
        "Receipt #: {}".format(receipt["receipt_id"]),
        "Date     : {}".format(receipt["date"]),
        "Cashier  : {}".format(receipt.get("sold_by") or "-"),
        "-" * w,
        "{:<20}{:>5}{:>9}{:>10}".format("Item", "Qty", "Price", "Total"),
        "-" * w,
    ]
    for l in receipt["lines"]:
        out.append("{:<20}{:>5}{:>9,.0f}{:>10,.0f}".format(l["name"][:19], l["qty"], l["price"], l["total"]))
    out += [
        "-" * w,
        "{:<24}{:>20}".format("GRAND TOTAL:", money(receipt["grand_total"])),
        "=" * w,
    ]
    if shop.get("terms"):
        out.append("Terms: {}".format(shop["terms"]).center(w))
    out.append("Thank you for shopping with us!".center(w))
    return "\n".join(out)


def save_receipt(receipt, shop, receipt_dir):
    """Always writes a TXT receipt; also writes a PDF if `fpdf` is installed.
    Returns the path of the preferred file to open (PDF if available)."""
    if not os.path.exists(receipt_dir):
        os.makedirs(receipt_dir)
    text = build_receipt_text(receipt, shop)
    txt_path = os.path.join(receipt_dir, "{}.txt".format(receipt["receipt_id"]))
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        from fpdf import FPDF
        pdf = FPDF(format=(80, 40 + 5 * (len(text.split("\n")))))
        pdf.set_margins(4, 4, 4)
        pdf.add_page()
        pdf.set_font("Courier", size=7)
        for line in text.split("\n"):
            pdf.cell(0, 4, line.encode("latin-1", "replace").decode("latin-1"), ln=True)
        pdf_path = os.path.join(receipt_dir, "{}.pdf".format(receipt["receipt_id"]))
        pdf.output(pdf_path)
        return pdf_path
    except Exception:
        return txt_path
