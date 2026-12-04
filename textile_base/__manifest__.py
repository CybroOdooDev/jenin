# -*- coding: utf-8 -*-
{
    'name': 'Textile Base',
    'version': '20.0.1.0.0',
    'summary': 'Base module for the textile ERP',
    'category': 'Manufacturing',
    'author': 'Shabeer',
    'depends': ['base', 'mail', 'hr', 'product', 'mrp'],
    'data': [
        'security/ir.access.csv',
        'views/res_partner_views.xml',
        'views/product_template_views.xml',
        'views/fabric_type_views.xml',
        'views/mrp_workcenter_views.xml',
        'views/res_config_settings_views.xml',
        'views/textile_menus.xml',
        'data/textile_data.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
