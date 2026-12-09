# -*- coding: utf-8 -*-
{
    'name': 'Textile Purchase',
    'version': '20.0.1.0.0',
    'summary': 'Material purchase orders workflow for Textile ERP',
    'category': 'Manufacturing',
    'author': 'Abin',
    'depends': ['base', 'textile_base', 'purchase', 'purchase_stock', 'stock', 'mail'],
    'data': [
        'security/textile_purchase_security.xml',
        'views/product_template_views.xml',
        'views/purchase_order_views.xml',
        'views/stock_picking_views.xml',
        'views/textile_menus.xml',
    ],
    'demo': [
        'data/textile_purchase_demo.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
