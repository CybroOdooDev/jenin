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
    'name': 'Textile Knitting',
    'version': '19.0.1.0.0',
    'summary': 'End-to-end knitting management for Textile ERP.',
    'category': 'Manufacturing',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'textile_base',
        'textile_hr',
        'product',
        'mrp',
        'stock',
        'hr',
        'mail',
        'purchase',
        'sale',
    ],
    'data': [
        "security/knitting_security.xml",
        "security/ir.model.access.csv",
        "data/sequence.xml",
        "data/knitting_break_reasons.xml",
        "data/knitting_knit_structures.xml",
        "data/knitting_department_data.xml",
        "views/knitting_program_views.xml",
        "views/mrp_production_views.xml",
        "views/mrp_workcenter_views.xml",
        "views/knitting_log_views.xml",
        "views/knitting_material_requisition_views.xml",
        "views/purchase_order_views.xml",
        "views/sale_order_views.xml",
        "views/product_template_views.xml",
        "views/knitting_dashboard_views.xml",
        "views/knitting_reporting_views.xml",
        "wizard/knitting_report_wizard_views.xml",
        "report/knitting_report_templates.xml",
        "views/knitting_menus.xml",
    ],
    'assets': {
        'web.assets_backend': [
            'textile_knitting/static/src/dashboard/knitting_dashboard.js',
            'textile_knitting/static/src/dashboard/knitting_dashboard.xml',
            'textile_knitting/static/src/dashboard/knitting_dashboard.scss',
        ],
        'web.assets_backend_lazy': [
            'textile_knitting/static/src/reporting/knitting_pivot_print.js',
            'textile_knitting/static/src/reporting/knitting_pivot_print.xml',
        ],
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'application': True,
}
