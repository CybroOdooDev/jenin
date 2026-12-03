# -*- coding: utf-8 -*-
{
    'name': 'Textile Quality',
    'version': '20.0.1.0.0',
    'summary': 'Quality Check Centre and quality control workflow for Textile ERP',
    'category': 'Manufacturing',
    'author': 'Abin',
    'depends': ['base', 'textile_base', 'textile_purchase', 'stock', 'mrp', 'product', 'uom', 'mail'],
    'data': [
        'security/textile_quality_security.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'data/quality_data.xml',
        'views/quality_config_views.xml',
        'views/quality_point_views.xml',
        'views/quality_check_views.xml',
        'views/quality_alert_views.xml',
        'views/stock_warehouse_views.xml',
        'views/stock_picking_views.xml',
        'views/mrp_production_views.xml',
        'views/purchase_order_views.xml',
        'views/material_qc_views.xml',
        'views/textile_quality_menus.xml',
    ],
    'demo': [
        'data/textile_quality_demo.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}

