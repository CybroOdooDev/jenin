# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    textile_process_type = fields.Selection(
        related='product_id.textile_process_type',
        string='Textile Process',
        store=True,
        readonly=False,
    )


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    has_textile_lines = fields.Boolean(
        string='Has Textile Lines',
        compute='_compute_has_textile_lines',
        store=True,
    )

    @api.depends('order_line.textile_process_type', 'order_line.display_type')
    def _compute_has_textile_lines(self):
        for order in self:
            order.has_textile_lines = any(
                not line.display_type
                and line.textile_process_type
                and line.textile_process_type != 'none'
                for line in order.order_line
            )

    def action_confirm(self):
        res = super().action_confirm()
        if self.env['ir.config_parameter'].sudo().get_bool('textile_base.auto_create_textile_planning'):
            self.filtered('has_textile_lines').action_create_textile_plannings()
        return res

    def action_create_textile_plannings(self):
        """Extensible hook overridden by process modules to create plannings from SO lines."""
        return True
