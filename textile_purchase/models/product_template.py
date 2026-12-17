# -*- coding: utf-8 -*-
from odoo import api, fields, models

CATEGORY_TO_MATERIAL_TYPE = {
    'textile_base.product_category_raw_fiber': 'raw_fiber',
    'textile_base.product_category_yarn': 'yarn',
    'textile_base.product_category_greige_fabric': 'greige_fabric',
    'textile_base.product_category_finished_fabric': 'finished_fabric',
    'textile_base.product_category_dyes_chemicals': 'dyes_chemicals',
    'textile_base.product_category_trims_accessories': 'trims',
    'textile_base.product_category_packaging': 'packaging',
}

CATEGORY_NAME_TO_MATERIAL_TYPE = {
    'raw fiber': 'raw_fiber',
    'yarn': 'yarn',
    'greige fabric': 'greige_fabric',
    'finished fabric': 'finished_fabric',
    'dyes & chemicals': 'dyes_chemicals',
    'trims & accessories': 'trims',
    'packaging': 'packaging',
}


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

    def _get_material_type_from_category(self, category):
        """Return the material_type matching a product category or its ancestors."""
        if not category:
            return False
        xmlid_map = {}
        for xmlid, mtype in CATEGORY_TO_MATERIAL_TYPE.items():
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                xmlid_map[rec.id] = mtype

        current = category
        while current:
            if current.id in xmlid_map:
                return xmlid_map[current.id]
            name_key = (current.name or '').strip().lower()
            if name_key in CATEGORY_NAME_TO_MATERIAL_TYPE:
                return CATEGORY_NAME_TO_MATERIAL_TYPE[name_key]
            current = current.parent_id
        return False

    @api.onchange('categ_id')
    def _onchange_categ_id_material_type(self):
        for template in self:
            material_type = template._get_material_type_from_category(template.categ_id)
            if material_type:
                template.material_type = material_type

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
            if vals.get('categ_id') and not vals.get('material_type'):
                category = self.env['product.category'].browse(vals['categ_id'])
                material_type = self._get_material_type_from_category(category)
                if material_type:
                    vals['material_type'] = material_type
        return super().create(vals_list)

    def write(self, vals):
        if 'categ_id' in vals and 'material_type' not in vals:
            category = self.env['product.category'].browse(vals['categ_id'])
            material_type = self._get_material_type_from_category(category)
            if material_type:
                vals = dict(vals, material_type=material_type)
        return super().write(vals)

