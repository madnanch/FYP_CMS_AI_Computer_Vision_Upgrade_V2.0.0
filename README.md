<div align="center">

<img src="./logo.png" alt="Dolmen Clothes Logo" width="260" />

# 👔 Clothes Management System — Dolmen Clothes

**A modern, zero-bloat desktop Inventory, POS & Profit Analytics suite for clothing retail shops.**
Built with pure **Python**, **Tkinter**, and **SQLite** — featuring live **Light & Dark themes**, atomic stock tracking, automated profit calculation, and calendar-driven printable reports.

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/GUI-Tkinter%20%2F%20ttk-0F766E?style=for-the-badge&logo=python&logoColor=white)](https://docs.python.org/3/library/tkinter.html)
[![Database](https://img.shields.io/badge/Database-SQLite3-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Theme](https://img.shields.io/badge/Theme-Light%20%26%20Dark-1E293B?style=for-the-badge)](#-key-features)
[![Tests](https://img.shields.io/badge/Tests-unittest%20(Core%20%2B%20GUI)-059669?style=for-the-badge)](#-testing)
[![Build](https://img.shields.io/badge/Package-PyInstaller%20EXE-D97706?style=for-the-badge)](#%EF%B8%8F-build-windows-executable)

<p>
  <a href="https://github.com/madnanch/FYP_CMS_V.1.0/raw/main/dist/main.exe">
    <img src="https://img.shields.io/badge/⬇%20Direct%20Download-Windows%20(.exe)-059669?style=for-the-badge&logo=windows&logoColor=white" alt="Direct Download Windows EXE" />
  </a>
  &nbsp;
  <a href="https://github.com/madnanch/FYP_CMS_V.1.0/releases">
    <img src="https://img.shields.io/badge/GitHub%20Releases-v1.0.0-1E293B?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Releases" />
  </a>
</p>

<p>
  <a href="#-overview">Overview</a> •
  <a href="#-key-features">Features</a> •
  <a href="#%EF%B8%8F-system-architecture">Architecture</a> •
  <a href="#-database-schema">Database</a> •
  <a href="#-role-based-access-control">RBAC</a> •
  <a href="#-proposal-requirement-mapping">Requirements</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-testing">Testing</a>
</p>

</div>

---

## 🌟 Overview

**Dolmen Clothes Management System (v2.0 — Computer Vision Edition)** is a complete offline desktop application engineered for clothing retailers, combining a zero-bloat **Tkinter + SQLite** retail backbone with a modular **`vision/` Computer Vision package** (PyTorch, Ultralytics YOLOv8, OpenCV, Fashion-CLIP / ResNet50, ONNX Runtime & FAISS).

<!-- Record a 60-second GIF of AI Auto-Tagging, Visual Search & YOLOv8 Checkout and save as benchmarks/demo.gif -->
<!-- ![Dolmen Clothes CMS — Computer Vision Demo](./benchmarks/demo.gif) -->

- **Categorized Clothing Inventory + AI Auto-Tagging** — Organize apparel by target group (**Men / Women / Kids**), season (**Summer / Winter / All Season**), **Color**, and **Apparel Type**, auto-filled from a garment photo via `vision/tagger.py`.
- **Top-5 Visual Search (CBIR) in POS** — Click **Search by Image** beside the POS text bar to retrieve the Top-5 visually similar in-stock garments via cosine similarity (`vision/cbir.py` + SQLite `item_embeddings` / FAISS).
- **Barcode-Free Visual Checkout & Fabric Defect QA** — Real-time **YOLOv8** counter detection for rapid POS billing and stock-intake stain/tear inspection (`vision/detector.py` + SQLite `quality_checks`).
- **Strict Stock Integrity & Automated Profit Engine** — Stock levels change *only* through **Sales** and **Purchases**, with SQLite WAL mode, rotating logs, daily automatic backups, and calendar-powered TXT/PDF reports.

---

## 🧠 Computer Vision & AI Upgrades (`vision/`)

| Upgrade | Module & Panel | Capabilities |
| :--- | :--- | :--- |
| **1. Automated Apparel Tagging** | `vision/tagger.py` → **Inventory** | Upload or webcam-capture a garment photo to auto-fill **Category**, **Season**, **Color**, and **Apparel Type** with confidence scores (Fashion-CLIP / OpenCLIP + perceptual LAB color extraction). |
| **2. Visual Search (CBIR)** | `vision/cbir.py` → **POS** | **Search by Image** button next to the POS search bar. Extracts L2-normalized CLIP / ResNet50 embeddings stored in SQLite (`item_embeddings`) and retrieves the **Top-5 similar in-stock garments** via FAISS / cosine similarity. |
| **3. Visual Checkout & Defect QA** | `vision/detector.py` → **POS & Stock Entry** | Real-time threaded **YOLOv8** (PyTorch / ONNX CPU) webcam detection with FPS & latency overlay for barcode-free counter billing, plus fabric stain/tear quality inspection logged to `quality_checks`. |
| **4. Quantitative Benchmarks** | `benchmarks/run_benchmarks.py` | Reproducible offline evaluation suite exporting accuracy, Top-1/Top-5 CBIR recall, CPU FPS, and ms/image latency to [benchmarks/results/BENCHMARKS.md](./benchmarks/results/BENCHMARKS.md). |

### 📊 Offline CPU Benchmarks & Ablation Study (`Intel Core i5-2430M CPU`)

| Module | Active Backend | Key Accuracy Metric | Avg CPU Latency | Throughput |
| :--- | :--- | :--- | :---: | :--- |
| **Apparel Auto-Tagging** | `fashion-clip` (OpenCLIP ViT-B-32) | Color Acc: **100.0%** | `417.1 ms` | Offline CPU |
| **Visual Search (CBIR)** | `fashion-clip` (512-d Cosine) | **Top-1: 100.0%** / **Top-5: 100.0%** / **MRR@5: 1.000** | `519.6 ms` | Beats ResNet50 (27.8% Top-1) |
| **Counter Detection** | `yolov8n-onnx` (ONNX Runtime 1.19) | 640×480 live frame localization | `307.2 ms` | **3.26 FPS** *(vs 3.10 FPS PyTorch)* |
| **Fabric Defect QA** | `anomaly-patch-fallback` *(or `defect-yolov8n`)* | Stain & Tear **F1: 100.0%** | `22.1 ms` | Stock Intake QA |

<p align="center">
  <img src="./benchmarks/results/cbir_ablation.png" alt="CBIR Ablation: OpenCLIP vs ResNet50 vs Spatial Descriptor" width="49%" />
  <img src="./benchmarks/results/detector_ablation.png" alt="YOLOv8n Ablation: PyTorch vs ONNX CPU" width="49%" />
</p>

> Full tables & JSON metrics in [benchmarks/results/BENCHMARKS.md](./benchmarks/results/BENCHMARKS.md). Run `pip install -r requirements.txt && python -m vision.setup_models` once while online to cache **YOLOv8n (ONNX)**, **OpenCLIP**, and **ResNet50** locally in `models/`, then reproduce anytime with `python benchmarks/run_benchmarks.py`.

---

## ✨ Key Features

| Module | Capabilities |
| :--- | :--- |
| 🏠 **Dashboard** | Live KPI cards (Total Stock, Today's Revenue, Today's Profit for Admin, Low-Stock Alerts), interactive **7-day sales chart**, and one-click low-stock jump list. |
| 🛒 **Point of Sale (POS)** | Fast search & filter chips, quick-add & quantity nudge controls, **real-time cart stock reservation** (prevents overselling), built-in **cash & change calculator**, and instant **TXT / PDF receipt** generation. |
| 📦 **Inventory Management** | Add, edit, and **soft-delete** clothing items (preserving historical sales/purchase data). Sortable columns (`▲`/`▼`), red low-stock highlighting (`≤ 5` units), price-margin warnings, and multi-attribute search (Name, ID, Category, Season, Low-Stock). |
| 🚚 **Stock Entry (Purchases)** | Restock items with category filtering, read-only display of stored cost/sale prices & current stock, automatic total cost calculation, and recent purchase audit log. |
| 📊 **Reports & Analytics** | **5 Time Periods** (Daily, Weekly, Monthly, Yearly, Custom) with an interactive clickable mini-calendar. **4 Report Sections**: Stock Valuation & Breakdown, Sales Summary, Purchases Summary, and Net Profit & Margin. Export to **TXT / PDF** or **Print** directly. |
| 🔐 **Auth & User Management** | First-run **System Admin** bootstrap, admin-authorized user registration, user CRUD & password resets, **PBKDF2-SHA256** salted hashing (100,000 iterations), and last-admin/self-deletion safeguards. |
| 🎨 **UI & Theming** | Hand-coded modern Tkinter interface with live **Light & Dark Mode** switching (preserving active screen), high-DPI Windows scaling (`SetProcessDpiAwareness`), toast notifications, and zero-overflow responsive layout (`1100×700` min). |

---

## 🏗️ System Architecture

The application follows a clean **3-tier modular architecture** with strict separation between UI, centralized business logic, and reporting/export services.

```mermaid
flowchart TB
    subgraph UI["🖥️ Presentation Layer (Tkinter / ttk)"]
        direction LR
        MAIN["main.py<br/>App Shell, Auth, RBAC Nav,<br/>Theme Toggle & High-DPI"]
        PANELS["panels.py<br/>Dashboard • POS • Inventory<br/>Purchases • Reports • Users • Settings"]
        COMP["components.py<br/>ModernButton, PasswordEntry,<br/>Sortable Treeview, Filter Chips"]
        CFG["config.py<br/>Light/Dark Themes, Fonts,<br/>Constants & Frozen Paths"]
    end

    subgraph CORE["⚙️ Business Logic & Data Layer"]
        DB["database.py (DBManager)<br/>Auth (PBKDF2-SHA256) • Atomic Sales<br/>Stock Movement • Profit Engine • Migrations"]
    end

    subgraph REP["📄 Reporting & Output Layer"]
        RPT["reports.py<br/>calendar Date Ranges • Report Builder<br/>TXT / PDF Export • Receipt Engine • Print"]
    end

    subgraph STORAGE["💾 Persistence & Outputs"]
        direction LR
        SQLITE[("clothes_system.db<br/>SQLite3")]
        REC["📁 receipts/<br/>TXT & PDF Receipts"]
        REPS["📁 reports/<br/>TXT & PDF Reports"]
        PRN["🖨️ Default Printer"]
    end

    MAIN --> PANELS
    PANELS --> COMP
    MAIN & PANELS & COMP --> CFG
    MAIN & PANELS --> DB
    PANELS --> RPT
    DB --> SQLITE
    RPT --> REC & REPS & PRN
```

### 🔄 Centralized Data & Stock Integrity Flow

```mermaid
flowchart LR
    A["📦 Inventory<br/>(Enter item & prices once)"] --> B["🚚 Stock Entry<br/>(+) Adds Stock<br/>Records Cost"]
    A --> C["🛒 New Sale (POS)<br/>(−) Deducts Stock<br/>Locks Profit"]
    B --> D[("SQLite DB<br/>Single Source of Truth")]
    C --> D
    D --> E["🧾 Receipt<br/>(TXT / PDF)"]
    D --> F["📊 Reports & Dashboard<br/>(Stock • Sales • Purchases • Profit)"]
```

> **Formula enforced in `database.py`:**
> `Profit = (Stored Sale Price − Stored Purchase Price) × Quantity` — calculated and locked at transaction time so historical profit remains accurate even if prices change later.

---

## 🗄️ Database Schema

`clothes_system.db` is created automatically on first launch and includes **safe automatic schema migrations** (upgrading older databases and migrating any legacy plain-text passwords to salted PBKDF2-SHA256 hashes).

```mermaid
erDiagram
    USERS {
        int id PK
        string username UK
        string password "Salted PBKDF2-SHA256"
        string role "admin | staff"
    }

    SHOP_INFO {
        int id PK "CHECK (id = 1)"
        string name
        string address
        string phone
        string terms
    }

    ITEMS {
        int id PK
        string name
        string category "Men | Women | Kids"
        string season "Summer | Winter | All Season"
        real purchase_price
        real sale_price
        int stock
        int active "1 = Active, 0 = Soft-Deleted"
    }

    SALES {
        int id PK
        string receipt_id
        int item_id FK
        int quantity
        real sale_price
        real cost_price
        real profit
        real total
        string date
        string sold_by
    }

    PURCHASES {
        int id PK
        int item_id FK
        int quantity
        real purchase_price
        real total_cost
        string date
        string added_by
    }

    ITEMS ||--o{ SALES : "sold in"
    ITEMS ||--o{ PURCHASES : "restocked via"
```

---

## 🔐 Role-Based Access Control

Access is enforced on every navigation event via `PAGE_ACCESS` in `main.py`:

| Screen / Capability | 👑 Admin | 👤 Staff |
| :--- | :---: | :---: |
| **Dashboard** (Stock, Revenue, Alerts) | ✅ *(+ Profit KPI)* | ✅ *(No Profit KPI)* |
| **New Sale (POS)** & Receipts | ✅ | ✅ |
| **Inventory** (Add / Edit / Soft-Delete) | ✅ | ❌ |
| **Stock Entry** (Purchases) | ✅ | ❌ |
| **Reports** (TXT / PDF / Print) | ✅ | ❌ |
| **User Management** (Add / Reset / Delete) | ✅ | ❌ |
| **Settings** (Shop Profile & Password) | ✅ | ❌ |
| **Light / Dark Theme Toggle** | ✅ | ✅ |

---

## ✅ Proposal Requirement Mapping

| # | Proposal Requirement | Implementation in Codebase |
| :-: | :--- | :--- |
| **1** | **User Registration & Authentication** | First-run *Create Admin Account* bootstrap; *Register here* on login (admin-authorized); **Users** panel (register / reset password / delete); Login & Logout; salted `PBKDF2-SHA256` hashing (`database.py`, `main.py`). |
| **2** | **Clothing Item Management** | **Inventory** panel → Add / Edit / Soft-Delete (`active = 0` preserves historical integrity). |
| **3** | **Item Search & Filtering** | Unified search on Inventory & POS by **Name, ID, or Any attribute** + **Category**, **Season**, and **Low-Stock** filter chips. |
| **4** | **Sales Management** | **New Sale (POS)** → atomic stock deduction in a single transaction; cart-aware oversell prevention; cash/change calculator; instant receipt generation. |
| **5** | **Purchase Management** | **Stock Entry** → purchased quantity added to inventory with full cost calculation and purchase audit history. |
| **6** | **Stock Updates** | Stock quantities change **strictly** through Sales and Purchases — never directly editable on item records. |
| **7** | **Report Generation** | **Reports** panel → Daily / Weekly / Monthly / Yearly / Custom; sections for Stock, Sales, Purchases & Profit; **Save TXT / PDF** and **Print**. |
| **8** | **Calendar Handling** | `calendar.monthrange`, `calendar.weekday`, `calendar.month_name`, `calendar.day_name`, and interactive mini-calendar (`reports.py`, `panels.py`). |
| **9** | **Centralized Data Entry** | Items & shop info are entered once and reused across POS, Stock Entry, Reports, Receipts, and Dashboard (`database.py`). |
| **10** | **Automated Profit Calculation** | `Profit = (sale_price − purchase_price) × qty` locked at sale time; prices are never manually typed during sales or purchases. |
| **11** | **Standard Library / Hand-Coded UI** | Built with `tkinter`, `sqlite3`, `calendar`, `datetime`, `hashlib`, `secrets`, `os`, `ctypes` — hand-coded UI without drag-and-drop builders. |

---

## 📁 Project Structure

```text
FYP_CMS_V.1.0/
├── main.py              # App entry point, login/registration, RBAC navigation, theme toggle
├── panels.py            # All 7 screens: Dashboard, POS, Inventory, Stock Entry, Reports, Users, Settings
├── database.py          # Centralized SQLite data & business logic (auth, stock, profit, migrations)
├── reports.py           # Calendar-based date ranges, report builder, TXT/PDF export, receipts & printing
├── components.py        # Reusable styled widgets (ModernButton, PasswordEntry, sortable tables)
├── config.py            # Light/Dark palettes, typography, categories, seasons, frozen path resolution
├── main.spec            # PyInstaller build specification for Windows standalone executable
├── logo.png             # Brand logo (full size)
├── logo_small.png       # Application window & sidebar icon
├── tests/
│   ├── test_core.py     # Unit tests for auth, inventory, sales, purchases, profit & reports
│   └── test_gui.py      # GUI tests: Light/Dark zero-overflow rendering, widgets & role guards
├── receipts/            # Auto-generated TXT & PDF sale receipts
├── reports/             # Auto-generated TXT & PDF business reports
└── dist/                # Compiled Windows executable output (main.exe)
```

---

## 🛠️ Tech Stack

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| **Language** | Python `3.8+` | Core runtime |
| **Desktop GUI** | `tkinter` / `ttk` | Hand-coded modern UI with Light & Dark themes |
| **Database** | `sqlite3` | Embedded local DB (`clothes_system.db`) with auto-migrations |
| **Security** | `hashlib` (`pbkdf2_hmac`), `secrets` | Salted PBKDF2-SHA256 password hashing & constant-time verification |
| **Date & Calendar** | `calendar`, `datetime` | Daily, Weekly (Mon–Sun), Monthly, Yearly & Custom period engine |
| **PDF Export** *(Optional)* | `fpdf` | Enables PDF receipts & reports (gracefully falls back to TXT without it) |
| **Packaging** *(Optional)* | `pyinstaller` | Bundles the app into a standalone Windows `.exe` via `main.spec` |

---

## 🚀 Quick Start

### 📥 Option A — Download Standalone Windows App *(No Python Required)*

Download and run the pre-built Windows executable directly:

| Download Source | Link |
| :--- | :--- |
| **Direct Download (`main.exe`)** | [Download `dist/main.exe`](https://github.com/madnanch/FYP_CMS_V.1.0/raw/main/dist/main.exe) |
| **GitHub Releases** | [View Releases (`v1.0.0`)](https://github.com/madnanch/FYP_CMS_V.1.0/releases) |

> **Tip:** Place `main.exe` in its own folder before launching — it automatically creates `clothes_system.db`, `receipts/`, and `reports/` beside the executable.

### 💻 Option B — Run from Source

#### Prerequisites
- **Python 3.8 or higher** (with Tkinter included — standard on Windows Python installers).

### 1. Clone & Navigate
```bash
git clone https://github.com/madnanch/FYP_CMS_V.1.0.git
cd FYP_CMS_V.1.0
```

### 2. Install Optional PDF Support
```bash
# Optional — enables PDF receipts & PDF report exports (TXT works out of the box)
pip install fpdf
```

### 3. Launch the Application
```bash
python main.py
```

> **First-Run Setup:** When launching with a fresh database, the app automatically prompts you to **create the initial System Admin account** before entering the dashboard.

---

## 🧪 Testing

The project includes an automated `unittest` suite covering both **core business logic** and **GUI rendering / overflow checks in Light & Dark modes**.

```bash
# Run the complete test suite (core logic + GUI tests)
python -m unittest discover tests -v
```

```bash
# Or run suites individually
python -m unittest tests.test_core -v
python -m unittest tests.test_gui -v
```

**What is verified:**
- ✅ User registration, salted password hashing, validation, and last-admin/self-deletion guards
- ✅ Item validation, multi-attribute search, category/season filtering, and soft-delete history retention
- ✅ Atomic sales, oversell prevention, automatic profit calculation, and purchase stock updates
- ✅ Calendar period computation (`Daily` / `Weekly` / `Monthly` / `Yearly` / `Custom`) and report accuracy
- ✅ Zero-overflow GUI rendering across all 7 screens at `1100×700` in **both Light and Dark mode**, theme persistence, sorting indicators, filter chips, POS change calculator, and RBAC guards

---

## 🏗️ Build Windows Executable

Package the application into a standalone Windows `.exe` using the included `main.spec`:

```bash
pip install pyinstaller
pyinstaller main.spec
```

The executable is generated at `dist/main.exe` with bundled assets and portable relative paths for `clothes_system.db`, `receipts/`, and `reports/`.

---

<div align="center">

### 👨‍💻 Credits

**Developed by:** Muhammad Adnan Saleem (BC140200545) &nbsp;|&nbsp; **Supervised by:** Sir Asadullah (Virtual University of Pakistan)

<sub>Final Year Project (FYP) — Clothes Management System v1.0</sub>

</div>
