from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    material_type = fields.Selection(
        selection=[
            ('yarn', 'Yarn'),
            ('greige_fabric', 'Greige Fabric'),
            ('finished_fabric', 'Finished Fabric'),
            ('dyes_chemicals', 'Dyes & Chemicals'),
            ('trims', 'Trims & Accessories'),
            ('packaging', 'Packaging'),
            ('other', 'Other Material'),
        ],
        string='Material Type',
        tracking=True,
    )
    material_composition = fields.Char(string='Composition')
    material_spec = fields.Char(
        string='Technical Specification',
        help='Yarn count, GSM, width, or construction details.',
    )

    @api.onchange('material_type')
    def _onchange_material_type(self):
        if not self.material_type:
            return
        if self.material_type in ('greige_fabric', 'finished_fabric'):
            self.is_material = False
        else:
            self.is_material = True
        if self.material_type == 'yarn':
            self.tracking = 'lot'
