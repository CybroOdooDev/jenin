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


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
    )


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    knitting_program_count = fields.Integer(
        string='Knitting Programmes',
        compute='_compute_knitting_program_count',
    )
    has_knitting_lines = fields.Boolean(
        compute='_compute_has_knitting_lines',
    )

    @api.depends('order_line.knitting_program_id')
    def _compute_knitting_program_count(self):
        for order in self:
            order.knitting_program_count = len(order.order_line.mapped('knitting_program_id'))

    @api.depends('order_line.textile_process_type', 'order_line.display_type')
    def _compute_has_knitting_lines(self):
        for order in self:
            order.has_knitting_lines = any(
                not line.display_type and line.textile_process_type == 'knitting'
                for line in order.order_line
            )

    def action_create_textile_plannings(self):
        res = super().action_create_textile_plannings()
        KnittingProgram = self.env['knitting.program']
        for order in self:
            lines = order.order_line.filtered(
                lambda line: not line.display_type
                and line.textile_process_type == 'knitting'
                and line.product_uom_qty > 0
                and not line.knitting_program_id
            )
            planned_date = (
                order.commitment_date.date()
                if order.commitment_date
                else fields.Date.context_today(order)
            )
            for line in lines:
                program = KnittingProgram.create({
                    'product_id': line.product_id.id,
                    'planned_qty': line.product_uom_qty,
                    'uom_id': line.product_uom_id.id,
                    'date': planned_date,
                    'knitting_type': 'weft',
                    'company_id': order.company_id.id,
                    'sale_order_id': order.id,
                    'sale_line_id': line.id,
                })
                program._onchange_product_id()
                if line.product_uom_id:
                    program.uom_id = line.product_uom_id
                program._onchange_planned_qty_bom()
                line.knitting_program_id = program.id
        return res

    def action_view_knitting_programs(self):
        self.ensure_one()
        programs = self.order_line.mapped('knitting_program_id')
        action = {
            'name': self.env._('Knitting Programmes'),
            'type': 'ir.actions.act_window',
            'res_model': 'knitting.program',
            'view_mode': 'list,form',
            'domain': [('id', 'in', programs.ids)],
            'context': {'default_sale_order_id': self.id},
        }
        if len(programs) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': programs.id,
            })
        return action
