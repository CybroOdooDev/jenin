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
from odoo.exceptions import ValidationError


class KnittingMaterialRequisitionLine(models.Model):
    _name = 'knitting.material.requisition.line'
    _description = 'Knitting Material Requisition Line'
    _order = 'id'

    requisition_id = fields.Many2one(
        'knitting.material.requisition',
        string='Material Requisition',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Yarn',
        required=True,
        domain="[('material_type', '=', 'yarn')]",
    )
    yarn_count = fields.Char(
        string='Yarn Count / Spec',
        related='product_id.material_spec',
        readonly=True,
    )
    requested_qty = fields.Float(required=True, default=1.0)
    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        required=True,
    )
    available_qty = fields.Float(
        related='product_id.qty_available',
        readonly=True,
    )
    shortage_qty = fields.Float(
        compute='_compute_shortage_qty',
    )
    notes = fields.Char()

    @api.depends('requested_qty', 'available_qty', 'uom_id', 'product_id.uom_id', 'requisition_id.state')
    def _compute_shortage_qty(self):
        for line in self:
            if line.requisition_id.state in ('issued', 'cancelled'):
                line.shortage_qty = 0.0
                continue
            if not line.product_id or line.requested_qty <= 0:
                line.shortage_qty = 0.0
                continue
            avail = line.available_qty
            if line.uom_id and line.product_id.uom_id and line.uom_id != line.product_id.uom_id:
                avail = line.product_id.uom_id._compute_quantity(avail, line.uom_id, round=False)
            shortage = max(0.0, line.requested_qty - avail)
            line.shortage_qty = line.uom_id.round(shortage) if line.uom_id else round(shortage, 4)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.uom_id:
            self.uom_id = self.product_id.uom_id

    @api.constrains('requested_qty')
    def _check_requested_qty(self):
        for line in self:
            if line.requested_qty <= 0:
                raise ValidationError(self.env._('Requested quantity must be greater than zero.'))
