# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    material_kind = fields.Selection(
        [('dye', 'Dye'), ('chemical', 'Chemical / Auxiliary')], string='Material Kind',
        help="Dyes follow the lab-to-bulk correction factor on dye batches; chemicals do not.")
    dye_class_id = fields.Many2one(
        'textile.lab.dye.class', string='Dye Class', ondelete='restrict',
        help="Reactive/direct/vat/sulphur for cotton, disperse for polyester, acid for nylon/wool/silk.")
