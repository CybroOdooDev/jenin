# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

FABRIC_TYPES = ('greige_fabric', 'finished_fabric')


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    textile_shade = fields.Char(string='Shade')
    textile_gsm = fields.Float(string='GSM')
    textile_width = fields.Float(string='Width (in)')
    textile_composition = fields.Char(
        string='Composition',
        related='product_id.product_tmpl_id.material_composition',
    )

    @api.constrains('textile_gsm', 'textile_width')
    def _check_textile_measures(self):
        for line in self:
            if line.textile_gsm < 0 or line.textile_width < 0:
                raise ValidationError(_('GSM and Width cannot be negative.'))

    def _get_missing_fabric_details(self):
        """Fabric lines need GSM and width; finished fabric also needs a shade."""
        self.ensure_one()
        material_type = self.product_id.product_tmpl_id.material_type
        if material_type not in FABRIC_TYPES:
            return []
        missing = []
        if material_type == 'finished_fabric' and not (self.textile_shade or '').strip():
            missing.append(_('Shade'))
        if not self.textile_gsm:
            missing.append(_('GSM'))
        if not self.textile_width:
            missing.append(_('Width'))
        return missing
