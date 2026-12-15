# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError


class TextileCapaMixin(models.AbstractModel):
    """Shared authorization and navigation helpers for Deviation & CAPA models."""

    _name = 'textile.capa.mixin'
    _description = 'Textile CAPA Workflow Mixin'

    def _check_qc_manager(self, message=None):
        """Ensure the current user belongs to Quality Manager (or runs as superuser)."""
        if self.env.su:
            return
        if not self.env.user.has_group('textile_quality.group_textile_qc_manager'):
            raise UserError(message or self.env._(
                'Only a Quality Manager can perform this action.'
            ))

    @staticmethod
    def _open_record_action(name, res_model, res_id=False, domain=None):
        """Build a standard window action for one record or a filtered list."""
        if res_id:
            return {
                'name': name,
                'type': 'ir.actions.act_window',
                'res_model': res_model,
                'view_mode': 'form',
                'res_id': res_id,
            }
        return {
            'name': name,
            'type': 'ir.actions.act_window',
            'res_model': res_model,
            'view_mode': 'list,form',
            'domain': domain or [],
        }

