# -*- coding: utf-8 -*-
{
    'name': 'Textile Knitting',
    'version': '20.0.1.0.0',
    'summary': 'Knitting programme planning, yarn lot traceability, roll weighing, and greige store transfer for Textile ERP',
    'category': 'Manufacturing',
    'author': 'Nashwa',
    'depends': ['base','textile_base','product','mrp',
    'stock',
    'hr',
    'mail','purchase'],
    'data': [
        "security/ir.access.csv",
        "data/sequence.xml",
        "views/knititng_program_views.xml",
        "views/mrp_production_views.xml",
        "views/product_template_views.xml",
"views/knitting_menus.xml"

    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
