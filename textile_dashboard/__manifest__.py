# -*- coding: utf-8 -*-
{
    'name': 'Textile Dashboard',
    'version': '20.0.1.0.0',
    'summary': 'Executive overview dashboard for Textile ERP',
    'category': 'Manufacturing',
    'author': 'Nashwa',
    'depends': [
        'base',
        'textile_base',
        'sale',
        'purchase',
    ],
    'data': [
        'views/textile_dashboard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'textile_dashboard/static/src/dashboard/textile_dashboard.js',
            'textile_dashboard/static/src/dashboard/textile_dashboard.xml',
            'textile_dashboard/static/src/dashboard/textile_dashboard.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
