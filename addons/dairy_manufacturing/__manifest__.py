{
    "name": "Dairy Manufacturing & Inventory",
    "version": "20.0.1.0.0",
    "category": "Operations/Dairy",
    "summary": "Cheese Factory Production Batches (Yield %, Costing, WAC), Inventory Movements, Product Sales & Purchases",
    "author": "Ahmed Magdy",
    "license": "LGPL-3",
    "depends": ["dairy_core", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "views/manufacturing_views.xml",
    ],
    "installable": True,
    "application": False,
}
