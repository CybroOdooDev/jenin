# -*- coding: utf-8 -*-
{
    'name': 'Textile Sales',
    'version': '20.0.1.0.0',
    'summary': 'Quotation to dispatch workflow for textile fabric sales',
    'category': 'Manufacturing',
    'author': 'Textile ERP',
    'depends': [
        'textile_base',
        'textile_purchase',
        'textile_quality',
        'textile_gatepass',
        'sale_management',
        'sale_stock',
    ],
    'data': [
        'security/textile_sale_security.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/textile_menus.xml',
        'report/gatepass_templates.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
