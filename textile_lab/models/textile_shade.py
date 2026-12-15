# -*- coding: utf-8 -*-
from odoo import api, fields, models


class TextileShade(models.Model):
    _name = 'textile.shade'
    _description = 'Textile Shade'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'hex_code']

    name = fields.Char(required=True, tracking=True)
    hex_code = fields.Char(
        string='Colour', required=True, default='#FFFFFF', tracking=True,
        help="Pick the colour; its universal hex code (e.g. #1F3A93) identifies the shade.")
    partner_id = fields.Many2one(
        'res.partner', string='Buyer', domain="[('is_customer', '=', True)]", tracking=True,
        help="Set when the shade belongs to a buyer; leave empty for own-production shades.")
    image = fields.Image(string='Shade Card', max_width=1024, max_height=1024)
    recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Latest Approved Recipe', readonly=True, copy=False,
        domain="[('shade_id', '=', id), ('state', '=', 'approved')]")
    active = fields.Boolean(default=True)
    attribute_value_id = fields.Many2one(
        'product.attribute.value', string='Product Variant Value', readonly=True, copy=False)

    def _get_attribute_value(self):
        """Value of the product attribute "Shade" that stands for this shade."""
        self.ensure_one()
        shade = self.sudo()
        if not shade.attribute_value_id:
            attribute = self.env.ref('textile_lab.product_attribute_shade').sudo()
            value = attribute.value_ids.filtered(lambda v: v.name == shade.display_name)[:1]
            shade.attribute_value_id = value or self.env['product.attribute.value'].sudo().create({
                'name': shade.display_name, 'attribute_id': attribute.id})
        return shade.attribute_value_id

    @api.depends('name', 'hex_code')
    def _compute_display_name(self):
        for shade in self:
            shade.display_name = f"{shade.name} [{shade.hex_code}]" if shade.hex_code else shade.name
