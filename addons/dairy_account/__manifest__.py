{
    "name": "AG Dairy — Odoo Accounting Bridge",
    "version": "20.0.1.0.0",
    "category": "Operations/Dairy",
    "summary": "Optional bridge generating Odoo Vendor Bills & Customer Invoices (account.move) from AG Dairy operations",
    "author": "Ahmed Magdy",
    "license": "LGPL-3",
    "depends": ["dairy_core", "dairy_collection", "dairy_delivery", "dairy_manufacturing", "dairy_finance", "account"],
    "data": [
        "views/dairy_account_views.xml",
    ],
    "installable": True,
    "application": False,
}
