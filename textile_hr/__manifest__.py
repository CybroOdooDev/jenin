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
#    This program is distributed in the hope that it will be useful,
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
    'name': 'Textile Employees and Shifts',
    'version': '19.0.1.0.0',
    'category': 'Human Resources',
    'summary': 'Shift rosters, attendance, production hours, handovers, piece-rate wages and time off for textile mills.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'textile_base',
        'hr_attendance',
        'hr_holidays',
        'maintenance',
        'web',
    ],
    'data': [
        'security/textile_hr_security.xml',
        'security/ir.model.access.csv',
        'wizard/shift_assignment_wizard_views.xml',
        'views/textile_shift_views.xml',
        'views/hr_department_job_views.xml',
        'views/textile_hr_menus.xml',
        'views/textile_time_off_menus.xml',
        'views/textile_hr_reporting_views.xml',
    ],
    'demo': [
        'data/textile_shift_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'textile_hr/static/src/fields/shift_clock_field.js',
        ],
    },
    'images': ['static/description/banner.png'],
    'license': 'LGPL-3',
}
