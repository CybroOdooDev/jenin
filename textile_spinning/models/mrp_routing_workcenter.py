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
from odoo import api, fields, models


class MrpRoutingWorkcenter(models.Model):
    """Allow standalone spinning routing operations without requiring a BoM."""

    _inherit = 'mrp.routing.workcenter'

    bom_id = fields.Many2one(required=False)
    company_id = fields.Many2one(
        'res.company',
        related=False,
        compute='_compute_company_id',
        precompute=True,
        store=True,
        readonly=False,
    )

    @api.depends('bom_id.company_id', 'workcenter_id.company_id')
    def _compute_company_id(self):
        """Derive company from the BoM, falling back to the workcenter or current company."""
        for record in self:
            if record.bom_id:
                record.company_id = record.bom_id.company_id
            else:
                record.company_id = record.workcenter_id.company_id or self.env.company
