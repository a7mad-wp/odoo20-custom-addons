{
    "name": "Dairy Treasury, Payroll & Settlements",
    "version": "20.0.2.0.0",
    "category": "Operations/Dairy",
    "summary": "Multi-Treasury, Vouchers, Workers Payroll, Weekly Partner Statements (PDF) & Bulk Week Generation",
    "author": "Ahmed Magdy",
    "license": "LGPL-3",
    "depends": ["dairy_core", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "views/finance_views.xml",
        "report/weekly_settlement_report.xml",
    ],
    "installable": True,
    "application": False,
}
