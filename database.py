# FILE: database.py
"""
Central data & business-logic layer.

Every rule of the system (authentication, stock movement, automatic profit
calculation, reporting queries) lives here, so data is entered once and reused
by every screen (Centralized Data Entry). The Tkinter panels only call these
methods.
"""
import sqlite3
import hashlib
import json
import os
import secrets
import datetime
from config import (
    DB_NAME, DEFAULT_SHOP_NAME, CATEGORIES, SEASONS, ROLES,
    LOW_STOCK_LIMIT, BACKUP_DIR, AUTO_BACKUP_KEEP,
)

TIMESTAMP_FMT = "%Y-%m-%d %H:%M:%S"


# ----------------------------------------------------------------- passwords
def hash_password(password, salt=None):
    """Salted PBKDF2-SHA256 hash (standard library only)."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000).hex()
    return "{}${}".format(salt, digest)


def verify_password(password, stored):
    if not stored or "$" not in stored:
        return False
    salt = stored.split("$", 1)[0]
    return secrets.compare_digest(hash_password(password, salt), stored)


def now_str():
    return datetime.datetime.now().strftime(TIMESTAMP_FMT)


class DBManager:
    def __init__(self, db_path=DB_NAME):
        self.db_path = db_path
        self.init_db()

    # ------------------------------------------------------------ connection
    def _conn(self):
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    @staticmethod
    def _columns(cur, table):
        return [r[1] for r in cur.execute("PRAGMA table_info({})".format(table)).fetchall()]

    # ---------------------------------------------------------------- schema
    def init_db(self):
        conn = self._conn()
        cur = conn.cursor()

        cur.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS shop_info (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            name TEXT, address TEXT, phone TEXT, terms TEXT)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, category TEXT, season TEXT,
            purchase_price REAL, sale_price REAL, stock INTEGER,
            active INTEGER DEFAULT 1,
            color TEXT DEFAULT '',
            apparel_type TEXT DEFAULT '',
            image_path TEXT DEFAULT '')''')

        cur.execute('''CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_id TEXT, item_id INTEGER, quantity INTEGER,
            sale_price REAL, profit REAL, total REAL, date TEXT,
            cost_price REAL, sold_by TEXT)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER, quantity INTEGER,
            purchase_price REAL, date TEXT,
            total_cost REAL, added_by TEXT)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS item_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            model_name TEXT NOT NULL,
            dim INTEGER NOT NULL,
            vector BLOB NOT NULL,
            image_path TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS quality_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            purchase_id INTEGER,
            status TEXT NOT NULL,
            defects_json TEXT DEFAULT '[]',
            image_path TEXT DEFAULT '',
            checked_by TEXT,
            date TEXT NOT NULL,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE)''')

        cur.execute('''CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT NOT NULL,
            entity TEXT NOT NULL,
            details TEXT DEFAULT '',
            timestamp TEXT NOT NULL)''')

        # Enable WAL mode for safe concurrent reads (UI + CV worker thread)
        try:
            cur.execute("PRAGMA journal_mode = WAL")
            cur.execute("PRAGMA synchronous = NORMAL")
        except sqlite3.DatabaseError:
            pass

        # ---- Safe migrations for databases created by older versions ----
        item_cols = self._columns(cur, "items")
        if "active" not in item_cols:
            cur.execute("ALTER TABLE items ADD COLUMN active INTEGER DEFAULT 1")
            cur.execute("UPDATE items SET active = 1")
        if "color" not in item_cols:
            cur.execute("ALTER TABLE items ADD COLUMN color TEXT DEFAULT ''")
        if "apparel_type" not in item_cols:
            cur.execute("ALTER TABLE items ADD COLUMN apparel_type TEXT DEFAULT ''")
        if "image_path" not in item_cols:
            cur.execute("ALTER TABLE items ADD COLUMN image_path TEXT DEFAULT ''")

        # Production query indexes
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(date)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sales_receipt ON sales(receipt_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchases(date)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_items_active_cat_sea ON items(active, category, season)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_embeddings_item_model ON item_embeddings(item_id, model_name)")
        sales_cols = self._columns(cur, "sales")
        if "cost_price" not in sales_cols:
            cur.execute("ALTER TABLE sales ADD COLUMN cost_price REAL")
            cur.execute("UPDATE sales SET cost_price = sale_price - (profit * 1.0 / quantity) WHERE quantity > 0")
        if "sold_by" not in sales_cols:
            cur.execute("ALTER TABLE sales ADD COLUMN sold_by TEXT")
        pur_cols = self._columns(cur, "purchases")
        if "total_cost" not in pur_cols:
            cur.execute("ALTER TABLE purchases ADD COLUMN total_cost REAL")
            cur.execute("UPDATE purchases SET total_cost = quantity * purchase_price")
        if "added_by" not in pur_cols:
            cur.execute("ALTER TABLE purchases ADD COLUMN added_by TEXT")

        # Older versions used "All" as a season value
        cur.execute("UPDATE items SET season='All Season' WHERE season='All'")

        # Upgrade legacy plain-text passwords to salted hashes
        for row in cur.execute("SELECT id, password FROM users").fetchall():
            if row["password"] and "$" not in row["password"]:
                cur.execute("UPDATE users SET password=? WHERE id=?", (hash_password(row["password"]), row["id"]))

        # Default shop info (edited later from Settings)
        if cur.execute("SELECT count(*) FROM shop_info").fetchone()[0] == 0:
            cur.execute("INSERT INTO shop_info VALUES (1, ?, ?, ?, ?)",
                        (DEFAULT_SHOP_NAME, "123 Market St", "0300-1234567", "No Returns"))

        conn.commit()
        conn.close()

    # ================================================================= USERS
    def admin_exists(self):
        conn = self._conn()
        n = conn.execute("SELECT count(*) FROM users WHERE role='admin'").fetchone()[0]
        conn.close()
        return n > 0

    def authenticate(self, username, password):
        """Returns the role on success, otherwise None."""
        conn = self._conn()
        row = conn.execute("SELECT password, role FROM users WHERE username=?", (username.strip(),)).fetchone()
        conn.close()
        if row and verify_password(password, row["password"]):
            return row["role"]
        return None

    def register_user(self, username, password, role, confirm=None):
        username = (username or "").strip()
        if not username or not password:
            raise ValueError("Username and password are required.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")
        if confirm is not None and confirm != password:
            raise ValueError("Passwords do not match.")
        if role not in ROLES:
            raise ValueError("Invalid role.")
        conn = self._conn()
        try:
            conn.execute("INSERT INTO users (username, password, role) VALUES (?,?,?)",
                         (username, hash_password(password), role))
            conn.commit()
        except sqlite3.IntegrityError:
            raise ValueError("Username already exists.")
        finally:
            conn.close()

    def list_users(self):
        conn = self._conn()
        rows = conn.execute("SELECT id, username, role FROM users ORDER BY id DESC").fetchall()
        conn.close()
        return rows

    def delete_user(self, user_id, current_username):
        conn = self._conn()
        try:
            row = conn.execute("SELECT username, role FROM users WHERE id=?", (user_id,)).fetchone()
            if not row:
                raise ValueError("User not found.")
            if row["username"] == current_username:
                raise ValueError("You cannot delete your own account while logged in.")
            if row["role"] == "admin":
                admins = conn.execute("SELECT count(*) FROM users WHERE role='admin'").fetchone()[0]
                if admins <= 1:
                    raise ValueError("Cannot delete the last admin account.")
            conn.execute("DELETE FROM users WHERE id=?", (user_id,))
            conn.commit()
        finally:
            conn.close()

    def reset_password(self, user_id, new_password):
        if not new_password or len(new_password) < 4:
            raise ValueError("Password must be at least 4 characters.")
        conn = self._conn()
        conn.execute("UPDATE users SET password=? WHERE id=?", (hash_password(new_password), user_id))
        conn.commit()
        conn.close()

    # ================================================================= ITEMS
    @staticmethod
    def _validate_item(name, category, season, purchase_price, sale_price):
        name = (name or "").strip()
        if not name:
            raise ValueError("Item name is required.")
        if category not in CATEGORIES:
            raise ValueError("Select a valid category ({}).".format(", ".join(CATEGORIES)))
        if season not in SEASONS:
            raise ValueError("Select a valid season ({}).".format(", ".join(SEASONS)))
        try:
            pp, sp = float(purchase_price), float(sale_price)
        except (TypeError, ValueError):
            raise ValueError("Prices must be numbers.")
        if pp <= 0 or sp <= 0:
            raise ValueError("Prices must be greater than zero.")
        return name, pp, sp

    def add_item(self, name, category, season, purchase_price, sale_price, opening_stock=0, user=None,
                 color="", apparel_type="", image_path=""):
        name, pp, sp = self._validate_item(name, category, season, purchase_price, sale_price)
        try:
            stock = int(opening_stock)
        except (TypeError, ValueError):
            raise ValueError("Opening stock must be a whole number.")
        if stock < 0:
            raise ValueError("Opening stock cannot be negative.")
        color = (color or "").strip()
        apparel_type = (apparel_type or "").strip()
        image_path = (image_path or "").strip()
        conn = self._conn()
        try:
            cur = conn.execute(
                "INSERT INTO items (name, category, season, purchase_price, sale_price, stock, active, "
                "color, apparel_type, image_path) VALUES (?,?,?,?,?,0,1,?,?,?)",
                (name, category, season, pp, sp, color, apparel_type, image_path))
            item_id = cur.lastrowid
            if stock > 0:
                # Opening stock is recorded as a purchase so reports stay consistent
                self._record_purchase(conn, item_id, stock, pp, user)
            conn.commit()
            return item_id
        finally:
            conn.close()

    def update_item(self, item_id, name, category, season, purchase_price, sale_price,
                    color=None, apparel_type=None, image_path=None):
        """Stock is intentionally NOT editable here: it only changes via sales/purchases."""
        name, pp, sp = self._validate_item(name, category, season, purchase_price, sale_price)
        conn = self._conn()
        existing = conn.execute("SELECT color, apparel_type, image_path FROM items WHERE id=?", (item_id,)).fetchone()
        c_val = (existing["color"] if existing else "") if color is None else (color or "").strip()
        t_val = (existing["apparel_type"] if existing else "") if apparel_type is None else (apparel_type or "").strip()
        i_val = (existing["image_path"] if existing else "") if image_path is None else (image_path or "").strip()
        conn.execute(
            "UPDATE items SET name=?, category=?, season=?, purchase_price=?, sale_price=?, "
            "color=?, apparel_type=?, image_path=? WHERE id=?",
            (name, category, season, pp, sp, c_val, t_val, i_val, item_id))
        conn.commit()
        conn.close()

    def deactivate_item(self, item_id):
        """Soft delete: keeps sales/purchase history intact for reports."""
        conn = self._conn()
        conn.execute("UPDATE items SET active=0 WHERE id=?", (item_id,))
        conn.commit()
        conn.close()

    def get_item(self, item_id):
        conn = self._conn()
        row = conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        conn.close()
        return row

    def search_items(self, text="", field="Any", category="All", season="All",
                     in_stock_only=False, low_stock_only=False):
        """Search by Name, ID or any attribute, with Category / Season filters."""
        sql = ("SELECT id, name, category, season, purchase_price, sale_price, stock, "
               "color, apparel_type, image_path FROM items WHERE active=1")
        params = []
        text = (text or "").strip()
        if text:
            if field == "ID":
                if not text.isdigit():
                    return []
                sql += " AND id=?"
                params.append(int(text))
            elif field == "Name":
                sql += " AND name LIKE ?"
                params.append("%{}%".format(text))
            else:  # Any attribute
                like = "%{}%".format(text)
                sql += (" AND (name LIKE ? OR category LIKE ? OR season LIKE ? "
                        "OR color LIKE ? OR apparel_type LIKE ? OR CAST(id AS TEXT)=?)")
                params += [like, like, like, like, like, text]
        if category and category != "All":
            sql += " AND category=?"
            params.append(category)
        if season and season != "All":
            sql += " AND season=?"
            params.append(season)
        if in_stock_only:
            sql += " AND stock > 0"
        if low_stock_only:
            sql += " AND stock <= ?"
            params.append(LOW_STOCK_LIMIT)
        sql += " ORDER BY id DESC"
        conn = self._conn()
        rows = conn.execute(sql, params).fetchall()
        conn.close()
        return rows

    # ================================================================= SALES
    def create_sale(self, cart, user=None):
        """
        cart: list of (item_id, qty). Prices and costs come ONLY from the database
        (no manual price entry). Stock is deducted atomically; the whole sale is
        rolled back if any line has insufficient stock.
        Returns a receipt dict.
        """
        if not cart:
            raise ValueError("Cart is empty.")
        merged = {}
        for item_id, qty in cart:
            qty = int(qty)
            if qty <= 0:
                raise ValueError("Quantity must be greater than zero.")
            merged[item_id] = merged.get(item_id, 0) + qty

        stamp = datetime.datetime.now()
        receipt_id = stamp.strftime("%Y%m%d%H%M%S%f")[:-3]
        date = stamp.strftime(TIMESTAMP_FMT)
        lines, grand_total, grand_profit = [], 0.0, 0.0

        conn = self._conn()
        try:
            for item_id, qty in merged.items():
                item = conn.execute("SELECT * FROM items WHERE id=? AND active=1", (item_id,)).fetchone()
                if not item:
                    raise ValueError("Item #{} no longer exists.".format(item_id))
                cur = conn.execute("UPDATE items SET stock = stock - ? WHERE id=? AND stock >= ?",
                                   (qty, item_id, qty))
                if cur.rowcount == 0:
                    raise ValueError("Not enough stock for '{}' (available: {}).".format(item["name"], item["stock"]))
                price, cost = item["sale_price"], item["purchase_price"]
                total = price * qty
                profit = (price - cost) * qty  # Automated profit calculation
                conn.execute(
                    "INSERT INTO sales (receipt_id, item_id, quantity, sale_price, profit, total, date, cost_price, sold_by) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (receipt_id, item_id, qty, price, profit, total, date, cost, user))
                lines.append({"id": item_id, "name": item["name"], "qty": qty, "price": price, "total": total})
                grand_total += total
                grand_profit += profit
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return {"receipt_id": receipt_id, "date": date, "lines": lines,
                "grand_total": grand_total, "profit": grand_profit, "sold_by": user}

    # ============================================================= PURCHASES
    @staticmethod
    def _record_purchase(conn, item_id, qty, cost, user):
        total = qty * cost
        conn.execute("UPDATE items SET stock = stock + ? WHERE id=?", (qty, item_id))
        conn.execute("INSERT INTO purchases (item_id, quantity, purchase_price, date, total_cost, added_by) "
                     "VALUES (?,?,?,?,?,?)", (item_id, qty, cost, now_str(), total, user))
        return total

    def add_purchase(self, item_id, qty, user=None):
        """Adds stock using the STORED purchase price (no manual price entry)."""
        try:
            qty = int(qty)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a whole number.")
        if qty <= 0:
            raise ValueError("Quantity must be greater than zero.")
        conn = self._conn()
        try:
            item = conn.execute("SELECT * FROM items WHERE id=? AND active=1", (item_id,)).fetchone()
            if not item:
                raise ValueError("Select a valid item.")
            total = self._record_purchase(conn, item_id, qty, item["purchase_price"], user)
            conn.commit()
            return total
        finally:
            conn.close()

    def recent_purchases(self, limit=15):
        conn = self._conn()
        rows = conn.execute("""
            SELECT p.date, i.name, p.quantity, p.purchase_price, p.total_cost, p.added_by,
                   COALESCE((SELECT q.status FROM quality_checks q
                             WHERE q.item_id = p.item_id
                             ORDER BY q.id DESC LIMIT 1), '-') AS qa_status
            FROM purchases p LEFT JOIN items i ON i.id = p.item_id
            ORDER BY p.id DESC LIMIT ?""", (limit,)).fetchall()
        conn.close()
        return rows

    # =============================================================== REPORTS
    # Dates are compared on the first 10 chars (YYYY-MM-DD) so old and new
    # timestamp formats both work.
    def report_data(self, start, end):
        """start/end: 'YYYY-MM-DD' strings (inclusive)."""
        s, e = str(start), str(end)
        conn = self._conn()
        try:
            sales = conn.execute("""
                SELECT count(DISTINCT receipt_id), COALESCE(sum(quantity),0),
                       COALESCE(sum(total),0), COALESCE(sum(profit),0),
                       COALESCE(sum(cost_price * quantity),0)
                FROM sales WHERE substr(date,1,10) BETWEEN ? AND ?""", (s, e)).fetchone()
            purchases = conn.execute("""
                SELECT count(*), COALESCE(sum(quantity),0), COALESCE(sum(total_cost),0)
                FROM purchases WHERE substr(date,1,10) BETWEEN ? AND ?""", (s, e)).fetchone()
            sold_items = conn.execute("""
                SELECT COALESCE(i.name, 'Item #' || s.item_id) AS name, sum(s.quantity) AS qty,
                       sum(s.total) AS revenue, sum(s.profit) AS profit
                FROM sales s LEFT JOIN items i ON i.id = s.item_id
                WHERE substr(s.date,1,10) BETWEEN ? AND ?
                GROUP BY s.item_id ORDER BY revenue DESC""", (s, e)).fetchall()
            purchased_items = conn.execute("""
                SELECT COALESCE(i.name, 'Item #' || p.item_id) AS name, sum(p.quantity) AS qty,
                       sum(p.total_cost) AS cost
                FROM purchases p LEFT JOIN items i ON i.id = p.item_id
                WHERE substr(p.date,1,10) BETWEEN ? AND ?
                GROUP BY p.item_id ORDER BY cost DESC""", (s, e)).fetchall()
            stock = conn.execute("""
                SELECT COALESCE(sum(stock),0), COALESCE(sum(stock*purchase_price),0),
                       COALESCE(sum(stock*sale_price),0), count(*)
                FROM items WHERE active=1""").fetchone()
            stock_groups = conn.execute("""
                SELECT category, season, count(*) AS products, COALESCE(sum(stock),0) AS qty
                FROM items WHERE active=1 GROUP BY category, season ORDER BY category, season""").fetchall()
            low_stock = conn.execute("""
                SELECT id, name, category, season, stock FROM items
                WHERE active=1 AND stock <= ? ORDER BY stock""", (LOW_STOCK_LIMIT,)).fetchall()
        finally:
            conn.close()
        return {
            "transactions": sales[0], "sold_qty": sales[1], "revenue": sales[2],
            "profit": sales[3], "cost_of_sales": sales[4],
            "purchase_count": purchases[0], "purchased_qty": purchases[1], "purchase_cost": purchases[2],
            "sold_items": [dict(r) for r in sold_items],
            "purchased_items": [dict(r) for r in purchased_items],
            "stock_qty": stock[0], "stock_value_cost": stock[1], "stock_value_sale": stock[2],
            "product_count": stock[3],
            "stock_groups": [dict(r) for r in stock_groups],
            "low_stock": [dict(r) for r in low_stock],
        }

    def daily_sales(self, days=7):
        """Returns [(date_obj, revenue), ...] for the last `days` days (oldest first)."""
        return [(d, rev) for d, rev, _ in self.daily_sales_detail(days)]

    def daily_sales_detail(self, days=7):
        """Returns [(date_obj, revenue, receipts_count), ...] for the last `days` days."""
        today = datetime.date.today()
        start = today - datetime.timedelta(days=days - 1)
        conn = self._conn()
        rows = conn.execute("""
            SELECT substr(date,1,10) AS d, sum(total), count(DISTINCT receipt_id)
            FROM sales WHERE substr(date,1,10) BETWEEN ? AND ? GROUP BY d""",
            (str(start), str(today))).fetchall()
        conn.close()
        by_day = {r[0]: (r[1] or 0.0, r[2] or 0) for r in rows}
        out = []
        for i in range(days):
            d = start + datetime.timedelta(days=i)
            rev, cnt = by_day.get(str(d), (0.0, 0))
            out.append((d, rev, cnt))
        return out

    def sale_days_in_month(self, year, month):
        """Returns a set of day numbers (1..31) that have at least one sale in the given month."""
        prefix = "{:04d}-{:02d}-".format(int(year), int(month))
        conn = self._conn()
        rows = conn.execute(
            "SELECT DISTINCT CAST(substr(date,9,2) AS INTEGER) FROM sales WHERE date LIKE ?",
            (prefix + "%",)).fetchall()
        conn.close()
        return {r[0] for r in rows if r[0]}

    def dashboard_stats(self):
        today = str(datetime.date.today())
        conn = self._conn()
        stock = conn.execute("SELECT COALESCE(sum(stock),0) FROM items WHERE active=1").fetchone()[0]
        rev, profit = conn.execute(
            "SELECT COALESCE(sum(total),0), COALESCE(sum(profit),0) FROM sales WHERE substr(date,1,10)=?",
            (today,)).fetchone()
        low = conn.execute("SELECT count(*) FROM items WHERE active=1 AND stock <= ?", (LOW_STOCK_LIMIT,)).fetchone()[0]
        conn.close()
        return {"stock": stock, "revenue": rev, "profit": profit, "low_stock": low}

    def stock_by_category(self):
        """Returns stock totals grouped by category (Men, Women, Kids)."""
        conn = self._conn()
        rows = conn.execute("""
            SELECT category, count(*) AS products, COALESCE(sum(stock), 0) AS qty
            FROM items WHERE active=1 GROUP BY category""").fetchall()
        conn.close()
        by_cat = {r["category"]: (r["products"], r["qty"]) for r in rows}
        return [{"category": c, "products": by_cat.get(c, (0, 0))[0], "qty": by_cat.get(c, (0, 0))[1]}
                for c in CATEGORIES]

    def recent_sales(self, limit=5):
        """Returns most recent sales grouped by receipt_id."""
        conn = self._conn()
        rows = conn.execute("""
            SELECT receipt_id, max(date) AS date, sum(quantity) AS qty, sum(total) AS total
            FROM sales GROUP BY receipt_id ORDER BY max(id) DESC LIMIT ?""", (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ============================================================ SHOP INFO
    def get_shop_info(self):
        conn = self._conn()
        row = conn.execute("SELECT * FROM shop_info WHERE id=1").fetchone()
        conn.close()
        return dict(row) if row else {"name": DEFAULT_SHOP_NAME, "address": "", "phone": "", "terms": ""}

    def update_shop_info(self, name, address, phone, terms):
        if not (name or "").strip():
            raise ValueError("Shop name is required.")
        conn = self._conn()
        conn.execute("UPDATE shop_info SET name=?, address=?, phone=?, terms=? WHERE id=1",
                     (name.strip(), address.strip(), phone.strip(), terms.strip()))
        conn.commit()
        conn.close()

    # ============================================== CV EMBEDDINGS & QUALITY
    def upsert_item_embedding(self, item_id, model_name, vector_bytes, dim, image_path=""):
        """Stores or replaces an item's normalized visual embedding for CBIR."""
        conn = self._conn()
        try:
            conn.execute("DELETE FROM item_embeddings WHERE item_id=? AND model_name=?",
                         (item_id, model_name))
            conn.execute(
                "INSERT INTO item_embeddings (item_id, model_name, dim, vector, image_path, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (item_id, model_name, int(dim), sqlite3.Binary(vector_bytes), image_path or "", now_str()))
            conn.commit()
        finally:
            conn.close()

    def get_item_embeddings(self, model_name=None, in_stock_only=True):
        """Returns stored embeddings joined with active item metadata."""
        sql = """
            SELECT e.id, e.item_id, e.model_name, e.dim, e.vector, e.image_path,
                   i.name, i.category, i.season, i.color, i.apparel_type,
                   i.sale_price, i.purchase_price, i.stock
            FROM item_embeddings e
            JOIN items i ON i.id = e.item_id
            WHERE i.active = 1
        """
        params = []
        if model_name:
            sql += " AND e.model_name = ?"
            params.append(model_name)
        if in_stock_only:
            sql += " AND i.stock > 0"
        sql += " ORDER BY e.id DESC"
        conn = self._conn()
        rows = conn.execute(sql, params).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def delete_item_embeddings(self, item_id):
        conn = self._conn()
        conn.execute("DELETE FROM item_embeddings WHERE item_id=?", (item_id,))
        conn.commit()
        conn.close()

    def add_quality_check(self, item_id, status, defects=None, image_path="", purchase_id=None, checked_by=None):
        """Logs a computer-vision fabric defect inspection result (PASS / FLAGGED)."""
        status = (status or "PASS").upper()
        if status not in ("PASS", "FLAGGED"):
            raise ValueError("Quality status must be PASS or FLAGGED.")
        conn = self._conn()
        try:
            cur = conn.execute(
                "INSERT INTO quality_checks (item_id, purchase_id, status, defects_json, image_path, checked_by, date) "
                "VALUES (?,?,?,?,?,?,?)",
                (item_id, purchase_id, status, json.dumps(defects or []), image_path or "", checked_by, now_str()))
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def recent_quality_checks(self, limit=20):
        conn = self._conn()
        rows = conn.execute("""
            SELECT q.id, q.date, q.item_id, i.name, q.status, q.defects_json, q.image_path, q.checked_by
            FROM quality_checks q LEFT JOIN items i ON i.id = q.item_id
            ORDER BY q.id DESC LIMIT ?""", (limit,)).fetchall()
        conn.close()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["defects"] = json.loads(d.get("defects_json") or "[]")
            except Exception:
                d["defects"] = []
            out.append(d)
        return out

    # ================================================== AUDIT LOG & BACKUPS
    def log_audit(self, username, action, entity, details=""):
        conn = self._conn()
        try:
            conn.execute(
                "INSERT INTO audit_log (username, action, entity, details, timestamp) VALUES (?,?,?,?,?)",
                (username or "system", action, entity, details or "", now_str()))
            conn.commit()
        finally:
            conn.close()

    def recent_audit_logs(self, limit=50):
        conn = self._conn()
        rows = conn.execute(
            "SELECT id, timestamp, username, action, entity, details FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def create_backup(self, backup_dir=BACKUP_DIR, keep=AUTO_BACKUP_KEEP):
        """Creates an atomic online SQLite snapshot and prunes old backups."""
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(backup_dir, "clothes_system_{}.db".format(stamp))
        src = self._conn()
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        # Prune oldest backups beyond `keep`
        files = sorted(
            [os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.endswith(".db")],
            key=os.path.getmtime,
            reverse=True,
        )
        for old in files[max(1, int(keep)):]:
            try:
                os.remove(old)
            except OSError:
                pass
        return dest

    def restore_backup(self, backup_path, username=None):
        """Safely restores the active database from a validated SQLite backup file."""
        if not backup_path or not os.path.exists(backup_path):
            raise ValueError("Backup file not found.")
        src = sqlite3.connect(backup_path)
        try:
            tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if not {"users", "items", "sales", "purchases"}.issubset(tables):
                raise ValueError("Selected file is not a valid Dolmen Clothes CMS backup.")
            dst = self._conn()
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        self.init_db()
        self.log_audit(username, "RESTORE", "database", os.path.basename(backup_path))
        return True
