# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Textile Weaving',
    'version': '19.0.1.0.0',
    'summary': (
        'Manages weaving operations, including warping, sizing, loom production, '
        'quality inspection, and grey fabric tracking.'
    ),
    'category': 'Manufacturing',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'textile_base',
        'textile_hr',
        'web',
        'mail',
        'mrp',
        'stock',
        'purchase',
        'sale',
    ],
    'data': [
        'security/weaving_security.xml',
        'security/ir.model.access.csv',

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
        'wizard/weaving_report_wizard_views.xml',
        'report/material_requisition_report.xml',
        'report/weaving_report_templates.xml',
        'views/weaving_menus.xml',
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
    'images': ['static/description/banner.jpg'],
    'application': True,
}
