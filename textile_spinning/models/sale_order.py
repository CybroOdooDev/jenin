# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Plan',
        readonly=True,
        copy=False,
    )


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    spinning_plan_count = fields.Integer(
        string='Spinning Plans',
        compute='_compute_spinning_plan_count',
    )
    has_spinning_lines = fields.Boolean(
        string='Has Spinning Lines',
        compute='_compute_has_spinning_lines',
    )

    @api.depends('order_line.spinning_plan_id')
    def _compute_spinning_plan_count(self):
        for order in self:
            order.spinning_plan_count = len(order.order_line.mapped('spinning_plan_id'))

    @api.depends('order_line.textile_process_type', 'order_line.display_type')
    def _compute_has_spinning_lines(self):
        for order in self:
            order.has_spinning_lines = any(
                not line.display_type and line.textile_process_type == 'spinning'
                for line in order.order_line
            )

    def action_create_textile_plannings(self):
        res = super().action_create_textile_plannings()
        SpinningPlan = self.env['textile.spinning.plan']
        for order in self:
            lines = order.order_line.filtered(
                lambda l: not l.display_type
                and l.textile_process_type == 'spinning'
                and l.product_uom_qty > 0
                and not l.spinning_plan_id
            )
            planned_date = (
                order.commitment_date.date()
                if order.commitment_date
                else fields.Date.context_today(order)
            )
            for line in lines:
                plan = SpinningPlan.create({
                    'yarn_id': line.product_id.id,
                    'planned_qty': line.product_uom_qty,
                    'uom_id': line.product_uom_id.id,
                    'planning_date': planned_date,
                    'company_id': order.company_id.id,
                    'sale_order_id': order.id,
                    'sale_line_id': line.id,
                })
                line.spinning_plan_id = plan.id
        return res

    def action_view_spinning_plans(self):
        self.ensure_one()
        plans = self.order_line.mapped('spinning_plan_id')
        action = {
            'name': _('Spinning Plans'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.spinning.plan',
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
