# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileQualityAlert(models.Model):
    """Connect Quality Alerts to formal Deviations and CAPAs."""

    _inherit = 'textile.quality.alert'

    deviation_ids = fields.One2many(
        comodel_name='textile.deviation',
        inverse_name='quality_alert_id',
        string='Deviations',
    )
    deviation_count = fields.Integer(
        string='Deviations',
        compute='_compute_deviation_capa_counts',
    )
    capa_ids = fields.Many2many(
        comodel_name='textile.capa',
        compute='_compute_deviation_capa_counts',
        string='CAPAs',
    )
    capa_count = fields.Integer(
        string='CAPAs',
        compute='_compute_deviation_capa_counts',
    )

    def _compute_deviation_capa_counts(self):
        for alert in self:
            devs = alert.deviation_ids
            if alert.check_id:
                devs |= alert.check_id.deviation_ids
            capas = devs.mapped('capa_ids')
            alert.deviation_count = len(devs)
            alert.capa_ids = capas
            alert.capa_count = len(capas)

    def _infer_deviation_stage(self):
        self.ensure_one()
        if self.check_id:
            return self.check_id._infer_deviation_stage()
        if self.picking_id:
            code = self.picking_id.picking_type_code
            if code == 'incoming':
                return 'incoming'
            if code == 'outgoing':
                return 'packaging'
        if self.production_id:
            prod_type = getattr(self.production_id, 'production_type', False)
            if prod_type in ('spinning', 'weaving', 'knitting', 'dyeing'):
                return prod_type
        return 'qc'

    def action_raise_deviation(self):
        """Raise a formal Deviation from this Quality Alert (or open existing one)."""
        self.ensure_one()
        existing = self.deviation_ids or (self.check_id.deviation_ids if self.check_id else self.env['textile.deviation'])
        if existing:
            if not existing.quality_alert_id:
                existing.quality_alert_id = self.id
            return self.action_view_deviations()
        severity = 'critical' if self.priority == '3' else ('minor' if self.priority == '0' else 'major')
        dev = self.env['textile.deviation'].create({
            'company_id': self.company_id.id,
            'quality_alert_id': self.id,
            'quality_check_id': self.check_id.id,
            'product_id': self.product_id.id,
            'lot_id': self.lot_id.id,
            'partner_id': self.partner_id.id,
            'purchase_id': self.purchase_id.id,
            'picking_id': self.picking_id.id,
            'production_id': self.production_id.id,
            'workcenter_id': self.workcenter_id.id,
            'reason_id': self.reason_id.id,
            'stage': self._infer_deviation_stage(),
            'classification': severity,
            'description': self.description or self.title,
            'immediate_action': self.action_corrective or '',
        })
        self.message_post(body=self.env._('Deviation %s raised from this Quality Alert.', dev.name))
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Deviation'),
            'textile.deviation',
            res_id=dev.id,
        )

    def action_view_deviations(self):
        self.ensure_one()
        devs = self.deviation_ids | (self.check_id.deviation_ids if self.check_id else self.env['textile.deviation'])
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Deviations'),
            'textile.deviation',
            res_id=devs[:1].id if len(devs) == 1 else False,
            domain=[('id', 'in', devs.ids)],
        )

    def action_view_capas(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('CAPAs'),
            'textile.capa',
            res_id=self.capa_ids[:1].id if len(self.capa_ids) == 1 else False,
            domain=[('id', 'in', self.capa_ids.ids)],
        )

