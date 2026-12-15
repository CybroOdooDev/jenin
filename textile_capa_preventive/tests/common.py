# -*- coding: utf-8 -*-
from odoo import Command

from odoo.addons.textile_capa_deviation.tests.common import TextileCapaCommon


class TextilePreventiveCommon(TextileCapaCommon):
    """Shared fixtures and helpers for Preventive CAPA surveillance tests."""

    def preventive_capa(self, product=None, lot_name='PREV-LOT-01', **capa_vals):
        product = product or self.yarn
        lot = self.create_lot(lot_name, product=product)
        dev = self.investigated(product_id=product.id, lot_id=lot.id)
        action = dev.with_user(self.qc_manager).action_raise_preventive_capa()
        capa = self.env['textile.capa'].browse(action['res_id']).with_user(self.qc_manager)
        if capa_vals:
            capa.write(capa_vals)
        return capa

    def completed_quality_check(self, product=None, lot=None, production=None, picking=None, pass_check=True):
        product = product or self.yarn
        team = self.env.ref('textile_quality.quality_team_main')
        vals = {
            'title': 'Surveillance Observed QC Check',
            'team_id': team.id,
            'product_id': product.id,
            'company_id': self.company.id,
        }
        if lot:
            vals['lot_ids'] = [Command.set([lot.id])]
        if production:
            vals['production_id'] = production.id
        if picking:
            vals['picking_id'] = picking.id
        qc = self.env['textile.quality.check'].create(vals)
        if pass_check:
            qc.do_pass()
        else:
            qc.do_fail()
        return qc

