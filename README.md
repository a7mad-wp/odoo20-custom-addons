# 🥛 AG Dairy ERP Suite for Odoo 20 (`AG للألبان`)

![Odoo](https://img.shields.io/badge/Odoo-20.0-714B67?logo=odoo&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![OWL](https://img.shields.io/badge/OWL-3.0-00A09D)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)
![OCA](https://img.shields.io/badge/Conventions-OCA%2020.0-brightgreen)

A modular, **OCA-compliant Odoo 20.0** vertical ERP suite built from scratch for **dairy collection centers, cheese factories, and dairy distributors** (`AG للألبان`), featuring **field-level Price Masking**, **Pont (Fat %) & cow-separation pricing**, **Cheese Factory production batches with WAC costing**, **Multi-Treasury & Weekly Partner Statements (QWeb PDF)**, an **OWL 3 Live KPI Dashboard**, a **secured REST API**, **100% Arabic (`ar_001`) localization**, and **automated `TransactionCase` test suites**.

---

## 📦 Architecture & Modules Overview (6 Core Modules + 4 Deployment Presets)

| Module | Technical Name | Version | Purpose |
| :--- | :--- | :--- | :--- |
| **AG Dairy Core** | `dairy_core` | `20.0.2.0.0` | System Settings (`res.config.settings`), Period Lock Date, Accounting Weeks, System-Calculated Shift Closures (with draft blocker), Maker-Checker Delete Request Wizard, Auto Price History, Partner Running Balances, and 3-tier `res.groups.privilege` (`Operator (No Prices)` → `Accountant` → `Manager`). |
| **Dairy Collection** | `dairy_collection` | `20.0.2.0.0` | Raw milk intake (`Fixed / kg` or `By Pont`), on-scale cow separation from buffalo milk (`cow_separated_kg`), 4 return/wastage scenarios, instant Weekly Audits (`compute_tank_stock()` single source of truth), QWeb PDF receipt slip, and secured `/api/v1/dairy/receipts` REST API. |
| **Dairy Delivery** | `dairy_delivery` | `20.0.2.0.0` | Raw milk deliveries (`Fixed / Pont`, `Per kg / Flat` transport fees, real-balance credit limit enforcement), internal center-to-factory transfers with transit loss, PostgreSQL `UNION ALL` analytical view (`dairy.milk.analysis`), and **OWL 3 Live Operations Dashboard**. |
| **Cheese Factory & Inventory** | `dairy_manufacturing` | `20.0.1.0.0` | Production batches (`Yield %`, auto weekly average raw milk cost, raw milk balance deduction), inventory items & stock movements with **Weighted Average Cost (WAC)**, finished product sales (`COGS` & `Gross Profit`), and raw material purchases. |
| **Finance, Treasury & Payroll** | `dairy_finance` | `20.0.2.0.0` | Multi-Treasury accounts (Cash Safe, Mobile Wallet, InstaPay, Bank) with negative-balance guard, `draft → posted → cancelled` immutable vouchers & transfers, farm advance limits, worker daily/monthly payroll, **Bulk Weekly Invoices & Statements** (Arabic QWeb PDF), and one-click Treasury payout. |
| **Odoo Accounting Bridge** *(Optional)* | `dairy_account` | `20.0.1.0.0` | Optional enterprise bridge (`depends: ['account']`) auto-generating `account.move` Vendor Bills (`in_invoice`) and Customer Invoices (`out_invoice` with separate transport revenue line) + Treasury journal linking. |
| **Deployment Presets** | `dairy_preset_*` | `20.0.1.0.0` | 4 one-click industry bundles: `dairy_preset_collection_center`, `dairy_preset_factory`, `dairy_preset_trader`, and `dairy_preset_full_erp`. |

---

## ✨ Key Odoo 20 Engineering Highlights

### 1. Three-Tier Security & Field-Level Price Masking (`dairy_core`)
- Uses Odoo 20's new **`res.groups.privilege`** + unified **`security/ir.access.csv`** (with Multi-Company record domains).
- **Operator (No Prices):** Records scale weights, fat %, separation, and shift closures while all price, subtotal, and balance fields are hidden at the ORM & View layer (`groups="dairy_core.group_dairy_accountant"`), while server-side `create()` / `write()` computes supplier & customer pricing safely via `.sudo()`.

### 2. Unified Balance & Costing Engines (Zero N+1 Queries)
- All real-time stock, treasury, and partner running balances (`compute_tank_stock`, `_compute_current_balance`, `_compute_dairy_balances`, `_compute_stock`) aggregate at the PostgreSQL level via **`_read_group()`** with explicit cache invalidation (`invalidate_recordset`).
- **Period Lock Date & Shift Guards:** Prevents backdating operational or financial documents on or before `dairy_lock_date`, blocks closing shifts when unconfirmed `draft` receipts/deliveries exist, and requires a mandatory `reopen_reason` to reopen closed accounting weeks.

### 3. Weekly Partner Settlements & Bulk Invoicing (`dairy_finance`)
- One-click **`Generate All Weekly Invoices`** on `dairy.accounting.week` aggregates every active farm's and customer's weekly buffalo/cow quantities, gross supply/sales, returns, and mid-week advances/payments into `dairy.partner.invoice`.
- Prints a detailed bilingual/Arabic **Weekly Statement & Invoice QWeb PDF** and settles directly via Treasury (`action_mark_paid`), automatically posting the payment voucher and transitioning farm receipts to `paid`.

### 4. Interactive OWL 3 Live Dashboard & SQL Analytics (`dairy_delivery`)
- Built natively for **Odoo 20 OWL 3** (`proxy()`, `onWillStart`, `useService("orm" | "action" | "notification")`).
- Backed by a custom PostgreSQL analytical view (`_auto = False`) unifying separated intake, good returns, operational wastage, internal transfers, manufacturing consumption, and deliveries.

### 5. Secured HTTP REST API (`dairy_collection`)
- Clean REST endpoints (`type='http'` + `request.make_json_response`) returning semantic HTTP status codes (`200`, `201`, `400`, `401`):
  - `GET /api/v1/dairy/receipts` — List milk receipts with separation & pricing breakdown.
  - `POST /api/v1/dairy/receipts` — Push scale receipts directly from external weighbridge software.
- Authenticated via `X-API-Key` header verified with constant-time `hmac.compare_digest()` against `ir.config_parameter` (`dairy.api_key`).

---

## 🚀 Local Setup & Running Automated Tests (Docker)

1. **Clone the repository:**
   ```bash
   git clone -b 20.0-full-erp git@github.com:a7mad-wp/odoo20-custom-addons.git
   cd odoo20-custom-addons
   ```

2. **Start Odoo 20 & PostgreSQL 16:**
   ```bash
   docker compose up -d
   ```
   - Odoo UI: `http://localhost:8020`
   - Remote Debugger (`debugpy`): `0.0.0.0:5678`

3. **Install / Upgrade Suite & Run Automated `TransactionCase` Tests:**
   ```bash
   docker compose exec -T web odoo -c /etc/odoo/odoo.conf --no-http -d admin \
     -u dairy_core,dairy_collection,dairy_delivery,dairy_manufacturing,dairy_finance,dairy_preset_full_erp \
     --test-enable --stop-after-init \
     --test-tags /dairy_core,/dairy_collection,/dairy_delivery,/dairy_manufacturing,/dairy_finance
   ```

---

## 👨‍💻 Author

**Ahmed Magdy** — Odoo Developer (Odoo 16 / 18 / 19 / 20)
- **GitHub:** [github.com/a7mad-wp](https://github.com/a7mad-wp)
- **LinkedIn:** [linkedin.com/in/ahmed-magdy-odoo](https://linkedin.com/in/ahmed-magdy-odoo)
