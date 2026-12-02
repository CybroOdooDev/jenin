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
        self.is_material = self.material_type != 'finished_fabric'
        if self.material_type == 'yarn':
            self.tracking = 'lot'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('material_type'):
                vals['is_material'] = vals['material_type'] != 'finished_fabric'
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('material_type'):
            vals = dict(vals, is_material=vals['material_type'] != 'finished_fabric')
        return super().write(vals)
