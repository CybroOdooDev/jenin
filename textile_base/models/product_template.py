# -*- coding: utf-8 -*-
from odoo import api, fields, models

TEXTILE_PROCESS_SELECTION = [
    ('none', 'None / Standard'),
    ('spinning', 'Spinning'),
    ('weaving', 'Weaving'),
    ('knitting', 'Knitting'),
]


class ProductCategory(models.Model):
    _inherit = 'product.category'

    default_textile_process = fields.Selection(
        selection=TEXTILE_PROCESS_SELECTION,
        string='Default Textile Process',
        default='none',
        help='Default textile process assigned to products created in this category.',
    )


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_material = fields.Boolean(string='Material')
    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        help='Fabric type of this material.',
    )
    textile_process_type = fields.Selection(
        selection=TEXTILE_PROCESS_SELECTION,
        string='Textile Process Type',
        default='none',
        tracking=True,
        help='Textile manufacturing process used for this product.',
    )

    @api.onchange('categ_id')
    def _onchange_categ_id_textile_process(self):
        if self.categ_id and self.categ_id.default_textile_process and self.categ_id.default_textile_process != 'none':
            self.textile_process_type = self.categ_id.default_textile_process
