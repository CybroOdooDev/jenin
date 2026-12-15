# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .textile_log import blocked

_logger = logging.getLogger(__name__)


class TextileLabRecipe(models.Model):
    _name = 'textile.lab.recipe'
    _description = 'Dye Recipe'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'shade_id, version desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    shade_id = fields.Many2one('textile.shade', required=True, tracking=True, ondelete='restrict')
    fabric_product_id = fields.Many2one(
        'product.product', string='Fabric', tracking=True, domain=[('is_material', '=', True)],
        help="Base fabric this recipe was developed on.")
    version = fields.Integer(copy=False, readonly=True, help="Counted separately for each shade and fabric.")
    substrate_id = fields.Many2one('textile.lab.substrate', string='Substrate', tracking=True)
    shade_depth_id = fields.Many2one('textile.lab.shade.depth', string='Shade Depth', tracking=True)
    dye_class = fields.Char(string='Dye Class', compute='_compute_dye_class')
    formulation_method = fields.Selection(
        [('manual', 'Manual / Experience'), ('software', 'Colour Matching Software'),
         ('correction', 'Correction of a Previous Recipe')], string='Formulated By', default='manual')
    liquor_ratio = fields.Float(
        string='Liquor Ratio', default=8.0, help="Litres of water per kg of fabric (e.g. 8 for 1:8).")
    start_temperature = fields.Float(string='Starting Temperature (°C)')
    heating_gradient = fields.Float(string='Heating Gradient (°C/min)')
    temperature = fields.Float(string='Dyeing Temperature (°C)')
    duration = fields.Float(string='Hold Time (min)')
    ph = fields.Float(string='pH', digits=(4, 1))
    cooling_note = fields.Char(string='Cooling')
    wash_off_sequence = fields.Text(string='Wash-off Sequence')
    state = fields.Selection(
        [('draft', 'Draft'), ('approved', 'Approved'), ('obsolete', 'Obsolete')],
        default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many('textile.lab.recipe.line', 'recipe_id', string='Materials', copy=True)
    notes = fields.Text()
    active = fields.Boolean(default=True)
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True, copy=False)
    approval_date = fields.Datetime(readonly=True, copy=False)
    buyer_id = fields.Many2one('res.partner', string='Buyer Approved For', readonly=True, copy=False)
    buyer_approved_on = fields.Date(readonly=True, copy=False)

    @api.depends('line_ids.dye_class_id')
    def _compute_dye_class(self):
        for recipe in self:
            recipe.dye_class = ', '.join(sorted(set(recipe.line_ids.dye_class_id.mapped('name'))))

    @api.constrains('shade_id', 'fabric_product_id', 'version')
    def _check_version_unique(self):
        for recipe in self:
            if self.search_count([
                    ('shade_id', '=', recipe.shade_id.id), ('fabric_product_id', '=', recipe.fabric_product_id.id),
                    ('version', '=', recipe.version), ('id', '!=', recipe.id)]):
                raise ValidationError(self.env._(
                    "This shade already has a recipe with that version for this fabric."))

    def _next_version(self, shade_id, fabric_id):
        last = self.with_context(active_test=False).search([
            ('shade_id', '=', shade_id), ('fabric_product_id', '=', fabric_id or False)],
            order='version desc', limit=1)
        return last.version + 1

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('version'):
                vals['version'] = self._next_version(vals.get('shade_id'), vals.get('fabric_product_id'))
        return super().create(vals_list)

    def write(self, vals):
        if 'state' in vals:
            for recipe in self:
                _logger.info("Recipe %s (id %s): %s -> %s (uid %s)",
                             recipe.display_name, recipe.id, recipe.state, vals['state'], self.env.uid)
        if ('fabric_product_id' in vals or 'shade_id' in vals) and 'version' not in vals:
            for recipe in self:
                super(TextileLabRecipe, recipe).write(dict(vals, version=self._next_version(
                    vals.get('shade_id', recipe.shade_id.id),
                    vals.get('fabric_product_id', recipe.fabric_product_id.id))))
            return True
        return super().write(vals)

    @api.depends('shade_id.name', 'shade_id.hex_code', 'fabric_product_id', 'version')
    def _compute_display_name(self):
        for recipe in self:
            if not recipe.shade_id:
                recipe.display_name = self.env._("New Recipe")
                continue
            parts = [f"{recipe.shade_id.name or ''} [{recipe.shade_id.hex_code or ''}]"]
            if recipe.fabric_product_id:
                parts.append(recipe.fabric_product_id.name)
            recipe.display_name = f"{' - '.join(parts)} v{recipe.version}"

    @api.depends('shade_id.name', 'version')
    def _compute_name(self):
        for recipe in self:
            recipe.name = f"{recipe.shade_id.name or ''} v{recipe.version}"

    def action_approve(self):
        if not self.env.user.has_group('textile_lab.group_textile_lab_user'):
            raise blocked(self, self.env._("Only a Lab User can approve recipes."))
        for recipe in self:
            if not recipe.line_ids:
                raise blocked(self, self.env._("Add at least one material to '%s' before approving.", recipe.name))
            old = self.search([
                ('shade_id', '=', recipe.shade_id.id), ('fabric_product_id', '=', recipe.fabric_product_id.id),
                ('state', '=', 'approved'), ('id', '!=', recipe.id)])
            old.state = 'obsolete'
            recipe.write({'state': 'approved', 'approved_by': self.env.user.id, 'approval_date': fields.Datetime.now()})
            recipe.shade_id.recipe_id = recipe
            recipe._advance_waiting_dips()
        return True

    def _advance_waiting_dips(self):
        """Lab dips waiting for this recipe can continue with sample dyeing."""
        self.ensure_one()
        dips = self.env['textile.lab.dip'].sudo().search([
            ('recipe_id', '=', self.id), ('state', '=', 'recipe_creation')])
        for dip in dips:
            dip.state = 'recipe_approved'
            dip.message_post(body=self.env._("Recipe %s was approved. You can start the sample dyeing.", self.display_name))
            if dip.user_id:
                dip.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=dip.user_id.id,
                    summary=self.env._("Start sample dyeing"),
                    note=self.env._("Recipe %s is approved.", self.display_name))

    def action_set_draft(self):
        self.filtered(lambda r: r.state == 'obsolete').write({'state': 'draft'})

    def action_new_version(self):
        self.ensure_one()
        new = self.copy({'version': self._next_version(self.shade_id.id, self.fabric_product_id.id), 'state': 'draft'})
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
    stage_id = fields.Many2one(
        'textile.lab.process.stage', string='Stage', required=True, ondelete='restrict',
        default=lambda self: self.env.ref('textile_lab.stage_dyeing', raise_if_not_found=False))
    material_kind = fields.Selection(related='product_id.material_kind')
    dye_class_id = fields.Many2one(related='product_id.dye_class_id', string='Dye Class')

    _amount_positive = models.Constraint('check(amount > 0)', 'The amount must be greater than zero.')

    def _check_recipe_editable(self):
        if self.recipe_id.filtered(lambda r: r.state == 'approved'):
            raise blocked(self, self.env._(
                "An approved recipe cannot be changed. Use New Version to make changes."))

    @api.model_create_multi
    def create(self, vals_list):
        recipes = self.env['textile.lab.recipe'].browse([v['recipe_id'] for v in vals_list if v.get('recipe_id')])
        if recipes.filtered(lambda r: r.state == 'approved'):
            raise blocked(self, self.env._("An approved recipe cannot be changed. Use New Version to make changes."))
        return super().create(vals_list)

    def write(self, vals):
        self._check_recipe_editable()
        return super().write(vals)

    def unlink(self):
        self._check_recipe_editable()
        return super().unlink()
