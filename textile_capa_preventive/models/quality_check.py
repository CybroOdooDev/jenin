# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileQualityCheck(models.Model):
    """Observe completed Quality Checks in Preventive CAPA scope."""

    _inherit = 'textile.quality.check'

    capa_check_id = fields.Many2one(
        comodel_name='textile.capa.check',
        string='Preventive Check',
        ondelete='set null',
        index=True,
        readonly=True,
    )
    capa_check_capa_id = fields.Many2one(
        comodel_name='textile.capa',
        string='Surveillance CAPA',
        related='capa_check_id.capa_id',
        store=True,
    )

    def write(self, vals):
        completing = self.browse()
        if vals.get('quality_state') in ('pass', 'fail'):
            completing = self.filtered(lambda c: c.quality_state not in ('pass', 'fail'))
        res = super().write(vals)
        if completing:
            self.env['textile.capa']._observe_check(completing)
        return res

    def _textile_surveillance_subject(self):
        """Describe this quality check's products, locations, work centers, and company."""
        self.ensure_one()
        mo = self.production_id
        picking = self.picking_id
        lot = self.lot_line_id or self.lot_ids[:1]

        products = self.product_id.product_tmpl_id
        if mo:
            products |= mo.product_id.product_tmpl_id | mo.move_raw_ids.product_id.product_tmpl_id
        if picking:
            products |= picking.move_ids.product_id.product_tmpl_id

        workcenters = self.env['mrp.workcenter']
        if mo:
            workcenters |= mo.workorder_ids.workcenter_id
            knit_wc = getattr(mo, 'knitting_machine_id', False)
            if knit_wc:
                workcenters |= knit_wc
        workcenters |= self.deviation_ids.workcenter_id

        locations = self.env['stock.location']
        if lot:
            locations |= lot.sudo().quant_ids.filtered(
                lambda q: q.location_id.usage == 'internal'
            ).location_id
        if mo:
            locations |= (mo.location_src_id | mo.location_dest_id)
        if picking:
            locations |= (picking.location_id | picking.location_dest_id).filtered(
                lambda l: l.usage == 'internal'
            )

        company = self.company_id or mo.company_id or picking.company_id or lot.company_id
        return {
            'products': products,
            'production': mo,
            'picking': picking,
            'workcenters': workcenters,
            'locations': locations,
            'company': company,
        }

    def _textile_surveillance_label(self):
        self.ensure_one()
        result_label = dict(self._fields['quality_state'].selection).get(self.quality_state, self.quality_state)
        target = self.production_id.name or self.picking_id.name or self.product_id.display_name or self.name
        return self.env._(
            'Quality Check %(check)s on %(target)s (%(result)s)',
            check=self.name,
            target=target,
            result=result_label,
        )

