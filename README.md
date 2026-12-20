# Odoo 20 Dairy Management Suite (`dairy_collection` & `dairy_delivery`)

Modular Odoo 20 custom addons built following **OCA standards** for managing daily milk collection from farm suppliers and milk delivery to factories/customers.

## Modules Included

### 1. `dairy_collection`
- Extends `res.partner` via XPath with `is_milk_supplier` and `default_milk_price`.
- Daily milk receipts (`dairy.milk.receipt`) with automatic sequence (`MRC/YYYY/XXXX`), chatter tracking, `@api.depends` stored totals, `@api.onchange` supplier pricing, and `@api.constrains` quality validations.
- Bulk Unit Price Update Wizard (`TransientModel`) using `active_ids` and single-query batch `write()`.
- Role-based Security (`Dairy / User` vs `Dairy / Manager`) with Multi-Company isolation (`ir.access.csv`) and Arabic translation (`i18n/ar.po`).

### 2. `dairy_delivery`
- Depends on `dairy_collection` (`Modular Architecture`).
- Extends `res.partner` with `is_milk_customer` and `default_sale_price`.
- Delivery orders (`dairy.milk.delivery`) with real-time available stock calculation using `_read_group()` (zero N+1 queries) and stock validation before delivery confirmation.

## Tech Stack
- **Odoo 20** (Python ORM, XML/XPath, Wizards, `ir.access.csv`, i18n)
- **PostgreSQL 16** & **Docker Compose** + **debugpy** (VS Code Remote Debugging)
