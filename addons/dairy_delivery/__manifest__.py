{
    'name': 'Dairy Delivery',
    'version': '20.0.1.0.0',
    'summary': 'Manage milk delivery orders to factories/customers with live stock check',
    'category': 'Operations',
    'author': 'Ahmed Magdy',
    'depends': ['dairy_collection', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/res_partner_views.xml',
        'views/milk_delivery_views.xml',
        'views/dairy_dashboard_views.xml',
        'report/milk_analysis_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dairy_delivery/static/src/dashboard/dairy_dashboard.js',
            'dairy_delivery/static/src/dashboard/dairy_dashboard.xml',
        ],
    },
    'application': True,
    'installable': True,
    'license': 'LGPL-3',
}
