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

    weaving_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Plan',
        readonly=True,
        copy=False,
    )


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    weaving_planning_count = fields.Integer(
        string='Weaving Plans',
        compute='_compute_weaving_planning_count',
    )
    has_weaving_lines = fields.Boolean(
        compute='_compute_has_weaving_lines',
    )

    @api.depends('order_line.weaving_planning_id')
    def _compute_weaving_planning_count(self):
        for order in self:
            order.weaving_planning_count = len(order.order_line.mapped('weaving_planning_id'))

    @api.depends('order_line.textile_process_type', 'order_line.display_type')
    def _compute_has_weaving_lines(self):
        for order in self:
            order.has_weaving_lines = any(
                not line.display_type and line.textile_process_type == 'weaving'
                for line in order.order_line
            )

    def action_create_textile_plannings(self):
        res = super().action_create_textile_plannings()
        WeavingPlan = self.env['textile.production.planning']
        for order in self:
            lines = order.order_line.filtered(
                lambda line: not line.display_type
                and line.textile_process_type == 'weaving'
                and line.product_uom_qty > 0
                and not line.weaving_planning_id
            )
            planned_date = (
                order.commitment_date.date()
                if order.commitment_date
                else fields.Date.context_today(order)
            )
            for line in lines:
                plan = WeavingPlan.create({
                    'fabric_id': line.product_id.id,
                    'planned_length': line.product_uom_qty,
                    'planned_length_uom_id': line.product_uom_id.id,
                    'planning_date': planned_date,
                    'company_id': order.company_id.id,
                    'sale_order_id': order.id,
                    'sale_line_id': line.id,
                })
                plan._onchange_fabric_id()
                line.weaving_planning_id = plan.id
        return res

    def action_view_weaving_plannings(self):
        self.ensure_one()
        plans = self.order_line.mapped('weaving_planning_id')
        action = {
            'name': self.env._('Weaving Plans'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.production.planning',
            'view_mode': 'list,form',
            'domain': [('id', 'in', plans.ids)],
            'context': {'default_sale_order_id': self.id},
        }
        if len(plans) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': plans.id,
            })
        return action
