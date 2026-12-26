{
    'name': 'Dairy Delivery',
    'version': '20.0.2.0.0',
    'summary': 'Milk delivery (Fixed/Pont, transport, credit limit), internal factory transfers, SQL report & OWL 3 Dashboard',
    'category': 'Operations/Dairy',
    'author': 'Ahmed Magdy',
    'depends': ['dairy_collection', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/res_partner_views.xml',
        'views/milk_delivery_views.xml',
        'views/dairy_dashboard_views.xml',
        'views/internal_transfer_views.xml',
        'report/milk_analysis_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dairy_delivery/static/src/dashboard/dairy_dashboard.js',
            'dairy_delivery/static/src/dashboard/dairy_dashboard.xml',
        ],
    },
    'application': False,
    'installable': True,
    'license': 'LGPL-3',
}
