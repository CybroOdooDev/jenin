# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileDyeBatchCorrection(models.Model):
    _name = 'textile.dye.batch.correction'
    _description = 'Dye Batch Correction'
    _order = 'date desc, id desc'

    batch_id = fields.Many2one('textile.dye.batch', required=True, ondelete='cascade')
    date = fields.Date(default=fields.Date.context_today, required=True)
    correction_type = fields.Selection(
        [('addition', 'Shade Addition (same bath)'), ('redye', 'Strip and Redye')],
        required=True, default='addition')
    reason = fields.Char(required=True)
    line_ids = fields.One2many('textile.dye.batch.correction.line', 'correction_id', string='Additions')


class TextileDyeBatchCorrectionLine(models.Model):
    _name = 'textile.dye.batch.correction.line'
    _description = 'Dye Batch Correction Material'

    correction_id = fields.Many2one('textile.dye.batch.correction', required=True, ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', string='Material', required=True, domain="[('is_material', '=', True)]")
    quantity = fields.Float(string='Quantity (kg)', digits=(16, 4), required=True)
