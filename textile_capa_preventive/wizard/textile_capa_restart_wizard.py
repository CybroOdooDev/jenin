# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileCapaRestartWizard(models.TransientModel):
    """Collect the reason before restarting a preventive CAPA cycle."""

    _name = 'textile.capa.restart.wizard'
    _description = 'Restart Preventive CAPA Cycle'

    capa_id = fields.Many2one(
        comodel_name='textile.capa',
        string='CAPA',
        required=True,
        readonly=True,
        ondelete='cascade',
    )
    reason = fields.Text(
        string='Reason',
        required=True,
        help='Explain why the preventive surveillance cycle is being restarted.',
    )

    def action_confirm(self):
        self.ensure_one()
        self.capa_id.action_restart_cycle(reason=self.reason)
        return {'type': 'ir.actions.act_window_close'}

