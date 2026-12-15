# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockPicking(models.Model):
    """Link Transfers to Deviations/CAPAs and block outgoing deliveries while open."""

    _inherit = 'stock.picking'

    deviation_ids = fields.One2many(
        comodel_name='textile.deviation',
        inverse_name='picking_id',
        string='Deviations',
    )
    deviation_count = fields.Integer(
        string='Deviations',
        compute='_compute_deviation_capa_stats',
    )
    open_deviation_count = fields.Integer(
        string='Open Deviations',
        compute='_compute_deviation_capa_stats',
    )
    capa_ids = fields.Many2many(
        comodel_name='textile.capa',
        compute='_compute_deviation_capa_stats',
        string='CAPAs',
    )
    capa_count = fields.Integer(
        string='CAPAs',
        compute='_compute_deviation_capa_stats',
    )

    @api.depends('deviation_ids', 'deviation_ids.status', 'deviation_ids.capa_ids.status')
    def _compute_deviation_capa_stats(self):
        for picking in self:
            devs = picking.deviation_ids
            capas = devs.mapped('capa_ids')
            picking.deviation_count = len(devs)
            picking.open_deviation_count = len(devs.filtered(lambda d: d.status != 'closed'))
            picking.capa_ids = capas
            picking.capa_count = len(capas)

    def button_validate(self):
        if not self.env.context.get('skip_quality_checks'):
            # Preserve failed-check error message when textile_sale is installed.
            if hasattr(self, '_check_failed_delivery_quality'):
                self._check_failed_delivery_quality()
            Deviation = self.env['textile.deviation']
            for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing'):
                Deviation._assert_no_open_deviations_capas(
                    [('picking_id', '=', picking.id)],
                    picking.display_name,
                )
        return super().button_validate()

    def action_raise_deviation(self):
        self.ensure_one()
        product = self.move_ids[:1].product_id
        lot = self.move_line_ids[:1].lot_id
        stage = 'incoming' if self.picking_type_code == 'incoming' else (
            'packaging' if self.picking_type_code == 'outgoing' else 'qc'
        )
        return {
            'name': self.env._('Raise Deviation'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.deviation',
            'view_mode': 'form',
            'context': {
                'default_company_id': self.company_id.id,
                'default_picking_id': self.id,
                'default_purchase_id': self.purchase_id.id,
                'default_partner_id': self.partner_id.id,
                'default_product_id': product.id if product else False,
                'default_lot_id': lot.id if lot else False,
                'default_stage': stage,
            },
        }

    def action_view_deviations(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Deviations'),
            'textile.deviation',
            res_id=self.deviation_ids[:1].id if len(self.deviation_ids) == 1 else False,
            domain=[('picking_id', '=', self.id)],
        )

    def action_view_capas(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('CAPAs'),
            'textile.capa',
            res_id=self.capa_ids[:1].id if len(self.capa_ids) == 1 else False,
            domain=[('id', 'in', self.capa_ids.ids)],
        )

