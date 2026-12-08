# -*- coding: utf-8 -*-
from odoo import _, fields, models


class SaleCommissionPlanAchievement(models.Model):
    _name = 'sale.commission.plan.achievement'
    _description = 'Commission Plan Achievement'
    _order = 'id'

    plan_id = fields.Many2one('sale.commission.plan', required=True, ondelete='cascade', index=True)

    type = fields.Selection([
        ('amount_sold', 'Amount Sold'),
        ('amount_invoiced', 'Amount Invoiced'),
        ('amount_paid', 'Amount Paid in Full'),
        ('qty_sold', 'Quantity Sold'),
        ('qty_invoiced', 'Quantity Invoiced'),
        ('margin', 'Margin'),
    ], index=True, required=True)

    product_id = fields.Many2one('product.product', 'Product')
    product_categ_id = fields.Many2one('product.category', 'Category')

    rate = fields.Float(
        'Rate',
        default=lambda self: 1 if self.plan_id.type == 'target' else 0.05,
        required=True,
    )

    def _compute_display_name(self):
        labels = dict(self._fields['type']._description_selection(self.env))
        for record in self:
            product_name = record.product_id.name or ''
            categ_name = record.product_categ_id.name or ''
            record_type = labels.get(record.type, '')
            record.display_name = _(
                '%(plan)s - %(type)s %(product)s %(categ)s',
                plan=record.plan_id.name or '',
                type=record_type,
                product=product_name,
                categ=categ_name,
            )

