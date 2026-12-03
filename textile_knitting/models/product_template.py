from odoo import api, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.onchange('material_type')
    def _onchange_material_type(self):
        if self.material_type == 'yarn':
            self.tracking = 'lot'
