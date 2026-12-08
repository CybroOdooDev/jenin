# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    textile_order_type = fields.Selection(
        [('sample', 'Sample'), ('bulk', 'Bulk')], string='Order Type', default='bulk', required=True,
        help="Bulk orders need an approved lab dip for every line that has a shade.")

    def action_confirm(self):
        for order in self.filtered(lambda o: o.textile_order_type == 'bulk'):
            for line in order.order_line.filtered('shade_id'):
                if line.lab_dip_id.state != 'approved' or line.lab_dip_id.shade_id != line.shade_id:
                    raise UserError(self.env._(
                        "Shade '%(shade)s' on %(product)s needs an approved lab dip before a bulk order can be confirmed.",
                        shade=line.shade_id.name, product=line.product_id.display_name))
        return super().action_confirm()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    shade_id = fields.Many2one('textile.shade', string='Shade')
    lab_dip_id = fields.Many2one(
        'textile.lab.dip', string='Lab Dip',
        domain="[('shade_id', '=', shade_id), ('partner_id', '=', parent.partner_id), ('state', '=', 'approved')]")
