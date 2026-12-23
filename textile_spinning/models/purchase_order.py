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

    spinning_requisition_id = fields.Many2one(
        'textile.spinning.material.requisition',
        copy=False,
    )

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Planning',
        copy=False,
        help='Spinning plan from which this purchase order was generated.',
    )

    spinning_production_id = fields.Many2one(
        'mrp.production',
        string='Spinning MO',
        readonly=True,
        copy=False,
        help='Spinning manufacturing order created after raw fiber receipt validation.',
    )

    spinning_production_count = fields.Integer(
        string='Spinning MO Count',
        compute='_compute_spinning_production_count',
    )

    def _compute_spinning_production_count(self):
        for order in self:
            order.spinning_production_count = 1 if order.spinning_production_id else 0

    def action_view_spinning_production(self):
        self.ensure_one()
        if not self.spinning_production_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Spinning Order'),
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': self.spinning_production_id.id,
            'target': 'current',
        }
