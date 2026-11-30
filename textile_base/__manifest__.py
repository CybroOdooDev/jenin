# -*- coding: utf-8 -*-
{
    'name': 'Textile Base',
    'version': '20.0.1.0.0',
    'summary': 'Base module for the textile ERP',
    'category': 'Manufacturing',
    'author': 'Shabeer',
    'depends': ['base', 'mail', 'hr', 'product', 'sale', 'stock', 'mrp', 'mrp_subcontracting'],
    'data': [
        'views/res_partner_views.xml',
        'views/product_template_views.xml',
        'views/stock_views.xml',
        'views/textile_menus.xml',
        'data/textile_data.xml',
        'data/textile_config.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
