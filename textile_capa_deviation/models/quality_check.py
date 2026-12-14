# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileQualityCheck(models.Model):
    """Link Quality Checks to Deviations and auto-raise Deviations on failure."""

    _inherit = 'textile.quality.check'

    deviation_ids = fields.One2many(
        comodel_name='textile.deviation',
        inverse_name='quality_check_id',
        string='Deviations',
    )
    deviation_count = fields.Integer(
        string='Deviations',
        compute='_compute_deviation_count',
    )

    def _compute_deviation_count(self):
        Deviation = self.env['textile.deviation']
        counts = {
            check.id: count
            for check, count in Deviation._read_group(
                [('quality_check_id', 'in', self.ids)],
                ['quality_check_id'],
                ['__count'],
            )
        }
        for check in self:
            check.deviation_count = counts.get(check.id, 0)

    def _infer_deviation_stage(self):
        self.ensure_one()
        if self.picking_id:
            code = self.picking_id.picking_type_code
            if code == 'incoming':
                return 'incoming'
            if code == 'outgoing':
                return 'packaging'
            return 'qc'
        if self.production_id:
            prod_type = getattr(self.production_id, 'production_type', False)
            if prod_type in ('spinning', 'weaving', 'knitting', 'dyeing'):
                return prod_type
        return 'qc'

    def _build_deviation_description(self):
        self.ensure_one()
        parts = [self.env._('Failed Quality Check: %s', self.title or self.name)]
        if self.product_id:
            parts.append(self.env._('Product: %s', self.product_id.display_name))
        if self.test_type == 'measure':
            unit = (' %s' % self.norm_unit) if self.norm_unit else ''
            parts.append(self.env._(
                'Measured: %(val).2f%(unit)s (Allowed: %(min).2f - %(max).2f%(unit)s)',
                val=self.measure,
                unit=unit,
                min=self.tolerance_min,
                max=self.tolerance_max,
            ))
        if self.additional_note:
            parts.append(self.env._('Remarks: %s', self.additional_note))
        return '\n'.join(parts)

    def _auto_create_deviation(self):
        """Auto-raise a Deviation when a Quality Check fails if none exists yet."""
        Deviation = self.env['textile.deviation']
        for check in self:
            if check.deviation_ids:
                continue
            lot = check.lot_line_id or check.lot_ids[:1]
            mo = check.production_id
            workcenter = (
                (getattr(mo, 'knitting_machine_id', False) or mo.workorder_ids[:1].workcenter_id)
                if mo else False
            )
            dev = Deviation.sudo().create({
                'company_id': check.company_id.id,
                'quality_check_id': check.id,
                'picking_id': check.picking_id.id,
                'purchase_id': check.picking_id.purchase_id.id if check.picking_id else False,
                'partner_id': check.partner_id.id,
                'production_id': mo.id if mo else False,
                'product_id': check.product_id.id,
                'lot_id': lot.id if lot else False,
                'workcenter_id': workcenter.id if workcenter else False,
                'stage': check._infer_deviation_stage(),
                'classification': 'major',
                'description': check._build_deviation_description(),
                'immediate_action': self.env._(
                    'Quality check %s failed. Material / batch placed under investigation.',
                    check.name,
                ),
                'raised_by': self.env.user.id,
            })
            check.message_post(body=self.env._(
                'Deviation %s auto-raised from failed Quality Check.', dev.name
            ))
            if mo:
                mo.message_post(body=self.env._(
                    'Quality check %(check)s failed. Deviation %(dev)s auto-raised.',
                    check=check.name,
                    dev=dev.name,
                ))
            elif check.picking_id:
                check.picking_id.message_post(body=self.env._(
                    'Quality check %(check)s failed. Deviation %(dev)s auto-raised.',
                    check=check.name,
                    dev=dev.name,
                ))

    def do_fail(self):
        res = super().do_fail()
        self._auto_create_deviation()
        return res

    def action_raise_deviation(self):
        """Open existing linked Deviation or raise one manually from this check."""
        self.ensure_one()
        if not self.deviation_ids:
            self._auto_create_deviation()
        return self.action_view_deviations()

    def action_view_deviations(self):
        self.ensure_one()
        return self.env['textile.capa.mixin']._open_record_action(
            self.env._('Deviations'),
            'textile.deviation',
            res_id=self.deviation_ids[:1].id if len(self.deviation_ids) == 1 else False,
            domain=[('quality_check_id', '=', self.id)],
        )

