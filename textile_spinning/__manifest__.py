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
    'name': 'Textile Spinning',
    'version': '19.0.1.0.0',
    'summary': 'Manages spinning production planning, fiber mixing ratios, stage operations, and yarn manufacturing orders.',
    'category': 'Manufacturing',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'textile_base',
        'web',
        'mail',
        'hr',
        'mrp',
        'stock',
        'purchase',
        'sale',
    ],
    'data': [
        'security/spinning_security.xml',
        'security/ir.model.access.csv',
        'data/spinning_sequence.xml',
        'data/spinning_operations_data.xml',
        'views/mrp_workcenter_views.xml',
        'views/mrp_production_views.xml',
        'views/purchase_order_views.xml',
        'views/sale_order_views.xml',
        'views/spinning_plan_views.xml',
        'views/material_requisition_views.xml',
        'views/shift_production_views.xml',
        'views/spinning_dashboard_views.xml',
        'report/material_requisition_report.xml',
        'views/spinning_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'textile_spinning/static/src/scss/spinning_dashboard.scss',
            'textile_spinning/static/src/js/spinning_dashboard.js',
            'textile_spinning/static/src/xml/spinning_dashboard.xml',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'application': True,
}
