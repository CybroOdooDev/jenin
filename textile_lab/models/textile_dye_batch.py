# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class TextileDyeBatch(models.Model):
    _name = 'textile.dye.batch'
    _description = 'Dye Batch'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default='New', copy=False, readonly=True)
    recipe_id = fields.Many2one(
        'textile.lab.recipe', required=True, tracking=True, domain="[('state', '=', 'approved')]")
    shade_id = fields.Many2one(related='recipe_id.shade_id', store=True)
    input_product_id = fields.Many2one(
        'product.product', string='Grey Fabric', required=True, tracking=True)
    output_product_id = fields.Many2one(
        'product.product', string='Dyed Fabric', required=True, tracking=True)
    weight = fields.Float(string='Fabric Weight (kg)', required=True, tracking=True)
    liquor_ratio = fields.Float(
        compute='_compute_liquor_ratio', store=True, readonly=False,
        help="Litres of water per kg of fabric. Defaults from the recipe.")
    liquor_volume = fields.Float(string='Liquor (L)', compute='_compute_liquor_volume', store=True)
    machine_id = fields.Many2one('mrp.workcenter', string='Machine')
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('dyeing', 'Dyeing'),
         ('done', 'Done'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many('textile.dye.batch.line', 'batch_id', string='Materials')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', copy=False, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    notes = fields.Text()

    _weight_positive = models.Constraint('check(weight > 0)', 'The fabric weight must be greater than zero.')

    @api.depends('recipe_id')
    def _compute_liquor_ratio(self):
        for batch in self:
            batch.liquor_ratio = batch.recipe_id.liquor_ratio

    @api.depends('weight', 'liquor_ratio')
    def _compute_liquor_volume(self):
        for batch in self:
            batch.liquor_volume = batch.weight * batch.liquor_ratio

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('textile.dye.batch') or 'New'
        batches = super().create(vals_list)
        batches.filtered(lambda b: not b.line_ids)._load_recipe_lines()
        return batches

    def write(self, vals):
        res = super().write(vals)
        if 'recipe_id' in vals:
            self.filtered(lambda b: b.state == 'draft')._load_recipe_lines()
        return res

    def _load_recipe_lines(self):
        for batch in self:
            batch.line_ids = [Command.clear()] + [
                Command.create({
                    'product_id': line.product_id.id,
                    'basis': line.basis,
                    'amount': line.amount,
                    'stage': line.stage,
                }) for line in batch.recipe_id.line_ids]

    def action_confirm(self):
        for batch in self:
            if batch.recipe_id.state != 'approved':
                raise UserError(self.env._("Only an approved recipe can be used for a dye batch."))
            if not batch.line_ids:
                raise UserError(self.env._("The batch has no materials."))
            batch._create_production()
            batch.state = 'confirmed'
        return True

    def _create_production(self):
        self.ensure_one()
        production = self.env['mrp.production'].create({
            'product_id': self.output_product_id.id,
            'product_qty': self.weight,
            'uom_id': self.output_product_id.uom_id.id,
            'origin': self.name,
            'company_id': self.company_id.id,
        })
        components = [(self.input_product_id, self.weight)] + [
            (line.product_id, line.quantity) for line in self.line_ids]
        kg = self.env.ref('uom.product_uom_kgm')
        commands = []
        for product, qty_kg in components:
            uom = product.uom_id
            qty = kg._compute_quantity(qty_kg, uom) if kg._has_common_reference(uom) else qty_kg
            commands.append(Command.create(production._get_move_raw_values(product, qty, uom)))
        production.move_raw_ids = commands
        production.action_confirm()
        self.production_id = production

    def action_start(self):
        self.write({'state': 'dyeing'})

    def action_done(self):
        for batch in self:
            production = batch.production_id
            if not production or production.state != 'done':
                raise UserError(self.env._(
                    "Finish the manufacturing order %s first.", production.name or ''))
            lots = production.lot_producing_ids | production.move_finished_ids.move_line_ids.lot_id
            lots.write({'shade_id': batch.shade_id.id})
            batch.state = 'done'
        return True

    def action_cancel(self):
        for batch in self:
            if batch.production_id and batch.production_id.state not in ('draft', 'cancel'):
                batch.production_id.action_cancel()
            batch.state = 'cancelled'

    def action_open_production(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'mrp.production',
            'res_id': self.production_id.id, 'view_mode': 'form',
        }


class TextileDyeBatchLine(models.Model):
    _name = 'textile.dye.batch.line'
    _description = 'Dye Batch Material'
    _order = 'id'

    batch_id = fields.Many2one('textile.dye.batch', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Material', required=True,
                                 domain="[('is_material', '=', True)]")
    basis = fields.Selection([('owf', '% o.w.f.'), ('gpl', 'g/l')], required=True, default='owf')
    amount = fields.Float(digits=(16, 4))
    stage = fields.Selection([('dyeing', 'Dyeing'), ('after', 'After-treatment')], default='dyeing')
    quantity = fields.Float(string='Quantity (kg)', digits=(16, 4), compute='_compute_quantity', store=True)

    @api.depends('basis', 'amount', 'batch_id.weight', 'batch_id.liquor_volume')
    def _compute_quantity(self):
        for line in self:
            if line.basis == 'owf':
                line.quantity = line.batch_id.weight * line.amount / 100.0
            else:
                line.quantity = line.batch_id.liquor_volume * line.amount / 1000.0
