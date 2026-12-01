# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class TextileLabRecipe(models.Model):
    _name = 'textile.lab.recipe'
    _description = 'Dye Recipe'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'shade_id, version desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    shade_id = fields.Many2one('textile.shade', required=True, tracking=True, ondelete='restrict')
    fabric_product_id = fields.Many2one(
        'product.product', string='Fabric', tracking=True,
        help="Base fabric this recipe was developed on.")
    version = fields.Integer(default=1, copy=False, readonly=True)
    liquor_ratio = fields.Float(
        string='Liquor Ratio', default=8.0, help="Litres of water per kg of fabric (e.g. 8 for 1:8).")
    temperature = fields.Float(string='Temperature (°C)')
    duration = fields.Float(string='Duration (min)')
    state = fields.Selection(
        [('draft', 'Draft'), ('approved', 'Approved'), ('obsolete', 'Obsolete')],
        default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many('textile.lab.recipe.line', 'recipe_id', string='Materials', copy=True)
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _version_uniq = models.Constraint(
        'unique(shade_id, version)', 'This shade already has a recipe with that version.')

    @api.depends('shade_id.name', 'version')
    def _compute_name(self):
        for recipe in self:
            recipe.name = f"{recipe.shade_id.name or ''} v{recipe.version}"

    def action_approve(self):
        if not self.env.user.has_group('textile_lab.group_textile_lab_manager'):
            raise UserError(self.env._("Only a Lab Manager can approve recipes."))
        for recipe in self:
            if not recipe.line_ids:
                raise UserError(self.env._("Add at least one material to '%s' before approving.", recipe.name))
            old = self.search([
                ('shade_id', '=', recipe.shade_id.id), ('state', '=', 'approved'), ('id', '!=', recipe.id)])
            old.state = 'obsolete'
            recipe.state = 'approved'
            recipe.shade_id.recipe_id = recipe
        return True

    def action_set_draft(self):
        self.filtered(lambda r: r.state == 'obsolete').write({'state': 'draft'})

    def action_new_version(self):
        self.ensure_one()
        last = self.search([('shade_id', '=', self.shade_id.id)], order='version desc', limit=1)
        new = self.copy({'version': last.version + 1, 'state': 'draft'})
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name,
            'res_id': new.id, 'view_mode': 'form', 'target': 'current',
        }


class TextileLabRecipeLine(models.Model):
    _name = 'textile.lab.recipe.line'
    _description = 'Dye Recipe Line'
    _order = 'sequence, id'

    recipe_id = fields.Many2one('textile.lab.recipe', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', string='Material', required=True, domain="[('is_material', '=', True)]")
    basis = fields.Selection(
        [('owf', '% o.w.f.'), ('gpl', 'g/l')], string='Basis', default='owf', required=True,
        help="% o.w.f. is percent on weight of fabric; g/l is grams per litre of liquor.")
    amount = fields.Float(required=True, digits=(16, 4))
    stage = fields.Selection(
        [('dyeing', 'Dyeing'), ('after', 'After-treatment')], default='dyeing', required=True)

    _amount_positive = models.Constraint('check(amount > 0)', 'The amount must be greater than zero.')
