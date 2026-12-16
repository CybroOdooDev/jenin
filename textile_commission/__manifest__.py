# -*- coding: utf-8 -*-
{
    'name': 'Textile Sales Commission',
    'version': '20.0.1.0.0',
    'category': 'Sales/Commission',
    'sequence': 105,
    'summary': 'Salesperson and sales team commission plans, targets, adjustments, and reporting',
    'description': """
Textile Sales Commission (Phase 1)
==================================
Community implementation of Odoo 20 Enterprise Sales Commission and Margin features:
- Linear and Tiered (OTC) commission plans per Salesperson or Sales Team
- Static and Dynamic manager targets with Monthly / Quarterly / Yearly periods
- Achievement rules: Amount Sold, Amount Invoiced, Amount Paid in Full, Qty Sold, Qty Invoiced, Margin
- Credit note deductions, manual adjustments with lock control, forecasts, and conflict detection
- Real-time SQL Commission and Achievement reports + Excel tier table export
""",
    'author': 'Textile ERP',
    'depends': ['textile_base', 'textile_sale', 'sale_management', 'sale_margin'],
    'data': [
        'wizard/sale_commission_add_multiple_user.xml',
        'wizard/sale_commission_plan_duplicated_users_wizard_views.xml',
        'views/sale_commission_plan_view.xml',
        'views/sale_commission_achievement_view.xml',
        'report/commission_report.xml',
        'report/achievement_report.xml',
        'views/sale_commission_menu.xml',
        'security/ir.access.csv',
    ],
    'assets': {
        'web.assets_backend': [
            'textile_commission/static/src/js/commission_plan_graph/commission_plan_graph.js',
            'textile_commission/static/src/js/commission_plan_graph/commission_plan_graph.scss',
            'textile_commission/static/src/js/commission_plan_graph/commission_plan_graph.xml',
            'textile_commission/static/src/js/commission_plan_list_renderer/commission_plan_list_renderer.js',
            'textile_commission/static/src/js/commission_plan_list_renderer/commission_plan_empty_screen.xml',
            'textile_commission/static/src/scss/commission_plan_empty_screen.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}

