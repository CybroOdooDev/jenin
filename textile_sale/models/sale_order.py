# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    is_textile_order = fields.Boolean(
        string='Textile Order',
        default=lambda self: bool(self.env.context.get('default_is_textile_order')),
        copy=True,
        tracking=True,
        help='Applies the textile buyer and fabric checks to this order.',
    )
    broker_id = fields.Many2one(
        'res.partner', string='Broker', domain="[('is_broker', '=', True)]",
        check_company=True, tracking=True,
    )
    broker_commission = fields.Float(string='Broker Commission (%)', tracking=True)
    agent_id = fields.Many2one(
        'res.partner', string='Agent', domain="[('is_agent', '=', True)]",
        check_company=True, tracking=True,
    )
    agent_commission = fields.Float(string='Agent Commission (%)', tracking=True)
    transporter_id = fields.Many2one(
        'res.partner', string='Transporter', domain="[('is_transporter', '=', True)]",
        check_company=True, tracking=True,
    )

    @api.constrains('broker_commission', 'agent_commission')
    def _check_commission(self):
        for order in self:
            if not all(0.0 <= rate <= 100.0
                       for rate in (order.broker_commission, order.agent_commission)):
                raise ValidationError(_('Commission must be between 0 and 100 percent.'))

    def action_confirm(self):
        self.filtered('is_textile_order')._check_textile_requirements()
        return super().action_confirm()

    def _check_textile_requirements(self):
        for order in self:
            partner = order.partner_id
            if not (partner.is_customer or partner.commercial_partner_id.is_customer):
                raise UserError(_(
                    '"%s" is not marked as a Buyer. Add the partner from '
                    'Trade Partners > Customers.', partner.display_name,
                ))
            problems = []
            for line in order.order_line.filtered(lambda l: not l.display_type and l.product_id):
                missing = line._get_missing_fabric_details()
                if missing:
                    problems.append('%s: %s' % (line.product_id.display_name, ', '.join(missing)))
            if problems:
                raise UserError(_(
                    'Fill in the fabric details before confirming %(order)s:\n%(lines)s',
                    order=order.name,
                    lines='\n'.join(problems),
                ))
