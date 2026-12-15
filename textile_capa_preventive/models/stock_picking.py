# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockPicking(models.Model):
    """Non-blocking preventive surveillance indicator on Stock Pickings."""

    _inherit = 'stock.picking'

    textile_surveillance_check_ids = fields.One2many(
        comodel_name='textile.capa.check',
        inverse_name='picking_id',
        string='Preventive Checks',
    )
    textile_surveillance_capa_ids = fields.Many2many(
        comodel_name='textile.capa',
        string='Surveillance CAPAs',
        compute='_compute_textile_surveillance',
    )
    textile_under_surveillance = fields.Boolean(
        string='Under Preventive Surveillance',
        compute='_compute_textile_under_surveillance',
        store=True,
    )
    textile_surveillance_reason = fields.Char(
        string='Surveillance Reason',
        compute='_compute_textile_surveillance',
    )
    textile_surveillance_count = fields.Integer(
        string='Preventive Check Count',
        compute='_compute_textile_surveillance',
    )

    @api.depends('textile_surveillance_check_ids', 'textile_surveillance_check_ids.capa_id', 'textile_surveillance_check_ids.state')
    def _compute_textile_surveillance(self):
        self.env['textile.capa.check']._populate_surveillance_stats(
            self, 'textile_surveillance_check_ids'
        )

    @api.depends('textile_surveillance_check_ids')
    def _compute_textile_under_surveillance(self):
        for rec in self:
            rec.textile_under_surveillance = bool(rec.textile_surveillance_check_ids)

    def action_cancel(self):
        res = super().action_cancel()
        self.mapped('textile_surveillance_check_ids')._void_cancelled_checks(
            self.env._('Transfer cancelled.')
        )
        return res

    def action_view_surveillance_checks(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Preventive Checks'),
            'textile.capa.check',
            domain=[('picking_id', '=', self.id)],
        )

