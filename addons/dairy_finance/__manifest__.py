{
    "name": "Dairy Treasury, Payroll & Settlements",
    "version": "20.0.1.0.0",
    "category": "Operations/Dairy",
    "summary": "Multi-Treasury (Cash/Wallet/InstaPay/Bank), Transfers, Expenses, Advances, Workers Payroll & Weekly Partner Settlements",
    "author": "Ahmed Magdy",
    "license": "LGPL-3",
    "depends": ["dairy_core", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "views/finance_views.xml",
    ],
    "installable": True,
    "application": False,
}
