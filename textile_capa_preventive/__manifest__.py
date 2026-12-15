# -*- coding: utf-8 -*-
{
    'name': 'Textile Preventive CAPA',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Preventive CAPAs with scope, recurring surveillance checks, and demonstrated effectiveness.',
    'description': """
Turns preventive CAPAs into scheduled, owned surveillance checks across products,
locations, and work centers/machines. Effectiveness verification and CAPA closure are
held until the surveillance schedule completes with zero overdue checks.
""",
    'author': 'Cybrosys Techno Solutions',
    'depends': ['textile_capa_deviation'],
    'data': [
        'security/ir.access.csv',
        'data/textile_capa_cron_data.xml',
        'views/textile_capa_check_views.xml',
        'wizard/textile_capa_restart_wizard_views.xml',
        'views/textile_capa_views.xml',
        'views/textile_deviation_views.xml',
        'views/textile_quality_check_views.xml',
        'views/mrp_production_views.xml',
        'views/stock_picking_views.xml',
        'views/menus.xml',
        'views/textile_reporting_views.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}

