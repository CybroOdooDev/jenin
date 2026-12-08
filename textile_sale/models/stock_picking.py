# -*- coding: utf-8 -*-
from odoo import _, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _check_failed_delivery_quality(self):
        """textile_quality blocks pending checks only; a sales delivery must
        also be blocked when a check has failed."""
        for picking in self:
            if picking.picking_type_code != 'outgoing' or not picking.sale_id:
                continue
            failed = picking.sudo().quality_check_ids.filtered(
                lambda c: c.quality_state == 'fail')
            if failed:
                raise UserError(_(
                    'Delivery %(picking)s cannot be validated. Failed quality checks: %(checks)s',
                    picking=picking.display_name,
                    checks=', '.join(failed.mapped('name')),
                ))

    def button_validate(self):
        if not self.env.context.get('skip_quality_checks'):
            self._check_failed_delivery_quality()
        return super().button_validate()
