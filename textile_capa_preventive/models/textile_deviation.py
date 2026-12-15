# -*- coding: utf-8 -*-
from odoo import Command, fields, models
from odoo.exceptions import UserError

from odoo.addons.textile_capa_deviation.models.textile_capa import _DEFAULT_CYCLES


class TextileDeviation(models.Model):
    """Allow raising Preventive CAPAs from Deviations and track findings back to CAPAs."""

    _inherit = 'textile.deviation'

    source_capa_id = fields.Many2one(
        comodel_name='textile.capa',
        string='Raised By CAPA',
        ondelete='set null',
        readonly=True,
        index=True,
        tracking=True,
    )
    source_capa_check_id = fields.Many2one(
        comodel_name='textile.capa.check',
        string='Raised By Surveillance Check',
        ondelete='set null',
        readonly=True,
    )

    def action_raise_preventive_capa(self):
        """Raise a Preventive CAPA alongside the Corrective one."""
        self._check_qc_manager(self.env._('Only a Quality Manager can raise a Preventive CAPA.'))
        self.ensure_one()
        if self.status == 'closed':
            raise UserError(self.env._(
                'Deviation %s is closed. Raise a new Deviation instead.', self.name
            ))
        product = self._textile_scope_product()
        trigger = 'batch' if product else 'time'
        capa = self.env['textile.capa'].sudo().create({
            'deviation_id': self.id,
            'capa_type': 'preventive',
            'assigned_to': self.env.user.id,
            'due_date': self.deadline_date,
            'company_id': self.company_id.id,
            'scope_product_ids': [Command.set(product.ids)],
            'scope_workcenter_ids': [Command.set(self.workcenter_id.ids)] if self.workcenter_id else False,
            'trigger_type': trigger,
            'cycle_count': _DEFAULT_CYCLES[trigger],
            'control_nature': 'campaign',
        })
        self.message_post(body=self.env._(
            'Preventive CAPA %(capa)s raised from deviation %(deviation)s.',
            capa=capa.name,
            deviation=self.name,
        ))
        return self._open_record_action(
            self.env._('Preventive CAPA'),
            'textile.capa',
            res_id=capa.id,
        )

