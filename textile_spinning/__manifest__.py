# -*- coding: utf-8 -*-
{
    'name': 'Textile Spinning',
    'version': '20.0.1.0.0',
    'summary': 'Manages spinning production planning, fiber mixing ratios, stage operations, and yarn manufacturing orders.',
    'category': 'Manufacturing',
    'author': 'Textile ERP',
    'depends': ['base', 'mail', 'textile_base', 'textile_purchase', 'stock', 'mrp', 'purchase', 'purchase_stock'],
    'data': [
        'security/ir.access.csv',
        'data/spinning_sequence.xml',
        'data/spinning_operations_data.xml',
        'views/mrp_workcenter_views.xml',
        'views/mrp_production_views.xml',
        'views/purchase_order_views.xml',
        'views/spinning_plan_views.xml',
        'views/spinning_menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
