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
from odoo import fields, models


class HrDepartment(models.Model):
    """Add a department code, a textile flag and default shifts to departments."""

    _inherit = 'hr.department'

    code = fields.Char(string='Department Code', copy=False, tracking=True)
    is_textile_department = fields.Boolean(string='Textile Department', default=False, copy=False)
    shift_ids = fields.Many2many(
        'textile.shift',
        string='Default Shifts',
        domain="['|', ('company_id', '=', False), ('company_id', 'in', allowed_company_ids)]",
    )
