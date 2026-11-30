# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_material = fields.Boolean(string='Material')
    secondary_uom_id = fields.Many2one(
        'uom.uom', string='Secondary Unit',
        help="Second unit tracked next to the main unit, e.g. metre for a fabric stocked in kg.")
    secondary_factor = fields.Float(
        string='Secondary per Main Unit', digits=(16, 6),
        help="Default quantity in the secondary unit for 1 main unit (e.g. 3.5 metres per kg). "
             "A lot can override it with its own measured value.")

    @api.constrains('secondary_uom_id', 'secondary_factor')
    def _check_secondary_uom(self):
        for product in self.filtered('secondary_uom_id'):
            if product.secondary_uom_id == product.uom_id:
                raise ValidationError(self.env._("The secondary unit must differ from the main unit."))
            if product.secondary_factor < 0:
                raise ValidationError(self.env._("The secondary factor cannot be negative."))
