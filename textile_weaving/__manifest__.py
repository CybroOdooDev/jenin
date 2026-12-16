# -*- coding: utf-8 -*-
{
    'name': 'Textile Weaving',
    'version': '20.0.1.0.0',
    'summary': 'Manages weaving operations, including warping, sizing, loom production, quality inspection, and grey fabric tracking.',
    'category': 'Manufacturing',
    'author': 'Jenin',
    'depends': ['base', 'mail', 'textile_base', 'textile_hr', 'textile_purchase', 'stock', 'mrp', 'hr', 'purchase', 'purchase_stock'],
    'data': ['security/weaving_security.xml',
             'security/ir.access.csv',

            'data/weaving_sequence.xml',
            'data/weaving_operations_data.xml',
            'data/weaving_department_data.xml',

             'views/mrp_production_views.xml',
             'views/purchase_order_views.xml',
             'views/sale_order_views.xml',
             'views/production_planning_views.xml',
             'views/material_requisition_views.xml',
             'views/shift_production_views.xml',
             'views/weaving_dashboard_views.xml',
             'views/weaving_reporting_views.xml',
             'views/weaving_menus.xml',
             'wizard/weaving_report_wizard_views.xml',
             'report/material_requisition_report.xml',
             'report/weaving_report_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'textile_weaving/static/src/scss/weaving_dashboard.scss',
            'textile_weaving/static/src/js/weaving_dashboard.js',
            'textile_weaving/static/src/xml/weaving_dashboard.xml',
        ],
        'web.assets_backend_lazy': [
            'textile_weaving/static/src/reporting/weaving_pivot_print.js',
            'textile_weaving/static/src/reporting/weaving_pivot_print.xml',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
