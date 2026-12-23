# 🥛 Odoo 20 Dairy Management Suite (`odoo20-custom-addons`)

![Odoo](https://img.shields.io/badge/Odoo-20.0-714B67?logo=odoo&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![OWL](https://img.shields.io/badge/OWL-3.0-00A09D)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)
![OCA](https://img.shields.io/badge/Conventions-OCA%2020.0-brightgreen)

A modular, **OCA-compliant Odoo 20.0** ERP suite built from scratch for managing **raw milk collection from farms/suppliers** and **milk delivery to factories/customers**, complete with an **OWL 3 Live KPI Dashboard**, a **secured REST API**, **SQL analytical views**, **QWeb PDF slips**, **Multi-Company security**, **Arabic localization**, and **automated `TransactionCase` unit tests**.

> 🎥 **Demo Video (2–3 min):** *[Coming Soon — Link to Loom / YouTube Demo]*

---

## 📦 Modules Overview

| Module | Technical Name | Depends | Purpose |
| :--- | :--- | :--- | :--- |
| **Dairy Collection** | `dairy_collection` | `base`, `mail` | Raw milk intake from suppliers, automated sequences (`MRC/YYYY/XXXX`), bulk price update wizard, QWeb PDF receipt slip, secured REST API, and Arabic `i18n/ar.po`. |
| **Dairy Delivery** | `dairy_delivery` | `dairy_collection`, `mail` | Milk deliveries to factories/customers (`MDL/YYYY/XXXX`), real-time available stock validation via `_read_group()`, SQL Pivot/Graph profit analysis, and an interactive **OWL 3 Live KPI Dashboard**. |

---

## ✨ Key Engineering Highlights

### 1. Interactive OWL 3 Live KPI Dashboard (`dairy_delivery`)
- Built with **Odoo 20 OWL 3** (`proxy()`, `onWillStart`, `useService("orm" | "action" | "notification")`).
- Real-time KPI cards (Total Collected, Total Delivered, Available Stock, Net Profit) with **live milk-type filters** and **clickable drill-down actions**.

### 2. Secured REST API (`dairy_collection`)
- Clean HTTP JSON endpoints (`type='http'` + `request.make_json_response`) returning proper HTTP status codes (`200`, `201`, `400`, `401`):
  - `GET /api/v1/dairy/receipts` — List milk receipts.
  - `POST /api/v1/dairy/receipts` — Create a new milk receipt.
- Authenticated via `X-API-Key` header verified with constant-time `hmac.compare_digest()` against `ir.config_parameter` (`dairy.api_key`).

**Example `curl` Request:**
```bash
curl -X GET "http://localhost:8020/api/v1/dairy/receipts" \
  -H "X-API-Key: dairy-secret-key-2026" \
  -H "X-Odoo-Database: admin"
```

### 3. Performance & Zero N+1 Queries
- Cross-module real-time stock validation in `dairy.milk.delivery` uses **`_read_group()`** for database-level aggregation (zero N+1 queries).
- PostgreSQL **B-Tree indexes** (`index=True`) on high-filter fields.
- Batch `write()` operations inside `dairy.bulk.price.wizard` (`TransientModel`).

### 4. Reporting & Analytics
- **QWeb PDF Report:** Printable `Milk Receipt Slip` (`dairy_collection`).
- **PostgreSQL Analytical View (`_auto = False`):** `dairy.milk.analysis` using `UNION ALL` to compute `in_qty`, `out_qty`, `net_qty`, `purchase_amount`, `sale_amount`, and `profit` with **Pivot & Graph** views.

### 5. Odoo 20 Security & Localization
- Uses Odoo 20's unified **`security/ir.access.csv`** with role-based groups (`Dairy / User` vs `Dairy / Manager`) and **Multi-Company** record domain isolation.
- Full **Arabic (`ar_001`)** translation (`i18n/ar.po`).

### 6. Automated Unit & Security Testing
- `TransactionCase` test suites (`tests/test_milk_receipt.py` & `tests/test_milk_delivery.py`) tagged with `@tagged('post_install', '-at_install')`.
- Covers business logic, `@api.constrains` (`ValidationError`), stock availability checks, and security boundaries (`AccessError`) — **100% passing (`0 failed, 0 errors`)**.

---

## 🚀 Local Setup & Running Tests (Docker)

1. **Clone the repository (branch `20.0`):**
   ```bash
   git clone -b 20.0 git@github.com:a7mad-wp/odoo20-custom-addons.git
   cd odoo20-custom-addons
   ```

2. **Start Odoo 20 & PostgreSQL 16:**
   ```bash
   docker compose up -d
   ```
   - Odoo UI: `http://localhost:8020`
   - Remote Debugger (`debugpy`): `0.0.0.0:5678`

3. **Install / Upgrade Modules & Run Automated Tests:**
   ```bash
   docker compose exec odoo odoo -d admin \
     -i dairy_collection,dairy_delivery \
     --test-enable --stop-after-init \
     --test-tags /dairy_collection,/dairy_delivery
   ```

---

## 👨‍💻 Author

**Ahmed Magdy** — Odoo Developer (Odoo 16 / 18 / 19 / 20)
- **GitHub:** [github.com/a7mad-wp](https://github.com/a7mad-wp)
- **LinkedIn:** [linkedin.com/in/ahmed-magdy-odoo](https://linkedin.com/in/ahmed-magdy-odoo)
