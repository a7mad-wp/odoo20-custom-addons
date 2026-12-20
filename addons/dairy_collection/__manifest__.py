{
    'name': 'Dairy Collection',
    'version': '20.0.1.0.0',
    'summary': 'Manage daily milk collection receipts from farm suppliers',
    'category': 'Operations',
    'author': 'Ahmed Magdy',
    'depends': ['base', 'mail'],
    'data': [
        'security/dairy_security.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/res_partner_views.xml',
        'views/milk_receipt_views.xml',
        'wizard/bulk_price_wizard_views.xml',
    ],
    'application': True,
    'installable': True,
    'license': 'LGPL-3',
}
