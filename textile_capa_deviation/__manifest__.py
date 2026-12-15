# -*- coding: utf-8 -*-
{
    'name': 'Textile CAPA & Deviations',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Quality Deviation and Corrective & Preventive Action (CAPA) management for Textile ERP',
    'description': """
Deviations classified by textile process stage, severity (Critical/Major/Minor), and
5M root cause, auto-raised from failed Quality Checks and operational events with
linked Corrective and Preventive Actions (CAPA) tracked from Open to Closed.
""",
    'author': 'Cybrosys Techno Solutions',
    'depends': ['textile_quality'],
    'data': [
        'security/ir.access.csv',
        'data/textile_sequences_data.xml',
        'views/textile_capa_views.xml',
        'views/textile_deviation_views.xml',
        'views/textile_quality_check_views.xml',
        'views/textile_quality_alert_views.xml',
        'views/stock_picking_views.xml',
        'views/mrp_production_views.xml',
        'views/stock_lot_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'views/textile_reporting_views.xml',
    ],
    'uninstall_hook': 'uninstall_hook',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}

