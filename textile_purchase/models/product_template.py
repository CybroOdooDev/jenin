# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    material_type = fields.Selection(
        selection=[
            ('raw_fiber', 'Raw Fiber'),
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

    @api.onchange('is_material')
    def _onchange_is_material_defaults(self):
        """Ensure textile materials are purchasable and inventory-tracked for QC receiving."""
        for template in self:
            if template.is_material:
                template.purchase_ok = True
                if template.type == 'consu' and not template.is_storable:
                    template.is_storable = True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_material'):
                vals.setdefault('purchase_ok', True)
                if vals.get('type', 'consu') == 'consu':
                    vals.setdefault('is_storable', True)
        return super().create(vals_list)

