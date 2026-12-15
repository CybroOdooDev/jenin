# -*- coding: utf-8 -*-
from odoo import api, fields, models


class MrpProduction(models.Model):
    """Link Manufacturing Orders to Deviations/CAPAs and block completion while open."""

    _inherit = 'mrp.production'

    deviation_ids = fields.One2many(
        comodel_name='textile.deviation',
        inverse_name='production_id',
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
        for mo in self:
            devs = mo.deviation_ids
            capas = devs.mapped('capa_ids')
            mo.deviation_count = len(devs)
            mo.open_deviation_count = len(devs.filtered(lambda d: d.status != 'closed'))
            mo.capa_ids = capas
            mo.capa_count = len(capas)

    def pre_button_mark_done(self):
        res = super().pre_button_mark_done()
        if not self.env.context.get('skip_quality_checks'):
            Deviation = self.env['textile.deviation']
            for mo in self:
                Deviation._assert_no_open_deviations_capas(
                    [('production_id', '=', mo.id)],
                    mo.display_name,
                )
        return res

    def action_raise_deviation(self):
        self.ensure_one()
        workcenter = getattr(self, 'knitting_machine_id', False) or self.workorder_ids[:1].workcenter_id
        lot = self.lot_producing_ids[:1]
        prod_type = getattr(self, 'production_type', False)
        stage = prod_type if prod_type in ('spinning', 'weaving', 'knitting', 'dyeing') else 'qc'
        return {
            'name': self.env._('Raise Deviation'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.deviation',
            'view_mode': 'form',
            'context': {
                'default_company_id': self.company_id.id,
                'default_production_id': self.id,
                'default_product_id': self.product_id.id,
                'default_lot_id': lot.id if lot else False,
                'default_workcenter_id': workcenter.id if workcenter else False,
                'default_stage': stage,
            },
        }

    def action_view_deviations(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Deviations'),
            'textile.deviation',
            res_id=self.deviation_ids[:1].id if len(self.deviation_ids) == 1 else False,
            domain=[('production_id', '=', self.id)],
        )

    def action_view_capas(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('CAPAs'),
            'textile.capa',
            res_id=self.capa_ids[:1].id if len(self.capa_ids) == 1 else False,
            domain=[('id', 'in', self.capa_ids.ids)],
        )

