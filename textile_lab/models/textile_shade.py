# -*- coding: utf-8 -*-
from odoo import fields, models


class TextileShade(models.Model):
    _name = 'textile.shade'
    _description = 'Textile Shade'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, copy=False, tracking=True)
    hex_code = fields.Char(string='Colour', default='#FFFFFF')
    partner_id = fields.Many2one(
        'res.partner', string='Buyer', domain="[('is_customer', '=', True)]", tracking=True,
        help="Leave empty for a general shade, or set the buyer who owns this shade.")
    image = fields.Image(string='Shade Card', max_width=1024, max_height=1024)
    recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Approved Recipe', readonly=True, copy=False,
        domain="[('shade_id', '=', id), ('state', '=', 'approved')]")
    active = fields.Boolean(default=True)

    _code_uniq = models.Constraint('unique(code)', 'The shade code must be unique.')
