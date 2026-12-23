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
from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    material_requisition_id = fields.Many2one(
        'textile.material.requisition',
        copy=False,
    )

    production_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        copy=False,
        help='Production planning record from which this purchase order was generated.',
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Weaving Order',
        readonly=True,
        copy=False,
        help='Manufacturing order created when the yarn receipt for this purchase order is validated.',
    )

    production_count = fields.Integer(
        string='Weaving Order Count',
        compute='_compute_production_count',
        help='Number of manufacturing orders linked to this purchase order.',
    )

    def _compute_production_count(self):
        for order in self:
            order.production_count = 1 if order.production_id else 0

    def action_view_production(self):
        self.ensure_one()
        if not self.production_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Weaving Order',
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': self.production_id.id,
            'target': 'current',
        }
