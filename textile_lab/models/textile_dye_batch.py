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
    partner_id = fields.Many2one(
        'res.partner', string='Buyer', domain="[('is_customer', '=', True)]",
        help="Set for bulk production for a buyer; needs the buyer's approved sample for this shade.")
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
    machine_type = fields.Selection(related='machine_id.machine_type')
    batch_type = fields.Selection(
        [('pilot', 'Pilot / Sample Machine'), ('bulk', 'Bulk')], default='bulk', required=True, tracking=True,
        help="Run a pilot first to check the lab-to-bulk correlation before the full lot.")
    lab_to_bulk_factor = fields.Float(
        string='Lab-to-Bulk Factor', default=1.0, digits=(6, 3), tracking=True,
        help="Bulk usually needs small dye adjustments compared with the lab recipe. "
             "Applied to dyes only; chemicals stay as in the recipe.")
    water_quality = fields.Char()
    correction_ids = fields.One2many('textile.dye.batch.correction', 'batch_id', string='Corrections')
    correction_count = fields.Integer(compute='_compute_correction_count')
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('dyeing', 'Dyeing'),
         ('done', 'Done'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many('textile.dye.batch.line', 'batch_id', string='Materials')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', copy=False, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    notes = fields.Text()

    _weight_positive = models.Constraint('check(weight > 0)', 'The fabric weight must be greater than zero.')

    @api.depends('correction_ids')
    def _compute_correction_count(self):
        for batch in self:
            batch.correction_count = len(batch.correction_ids)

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
                    'stage_id': line.stage_id.id,
                }) for line in batch.recipe_id.line_ids]

    def action_confirm(self):
        for batch in self:
            if batch.recipe_id.state != 'approved':
                raise UserError(self.env._("Only an approved recipe can be used for a dye batch."))
            if not batch.line_ids:
                raise UserError(self.env._("The batch has no materials."))
            if batch.partner_id and not self.env['textile.lab.dip'].search_count([
                    ('flow_type', '=', 'buyer'), ('partner_id', '=', batch.partner_id.id),
                    ('shade_id', '=', batch.shade_id.id), ('state', '=', 'approved')]):
                raise UserError(self.env._(
                    "%(buyer)s has no approved sample for shade '%(shade)s'. Get buyer approval before bulk production.",
                    buyer=batch.partner_id.name, shade=batch.shade_id.name))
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

    def action_recipe_from_corrections(self):
        """Copy the recipe into a new draft version that includes the additions made in bulk."""
        self.ensure_one()
        additions = self.correction_ids.filtered(lambda c: c.correction_type == 'addition').line_ids
        if not additions:
            raise UserError(self.env._("There are no additions on this batch to feed back into the recipe."))
        action = self.recipe_id.action_new_version()
        new = self.env['textile.lab.recipe'].browse(action['res_id'])
        new.formulation_method = 'correction'
        for product in additions.product_id:
            qty = sum(additions.filtered(lambda l: l.product_id == product).mapped('quantity'))
            line = new.line_ids.filtered(lambda l: l.product_id == product)[:1]
            if line and line.basis == 'gpl':
                line.amount += qty * 1000.0 / (self.liquor_volume or 1.0)
            elif line:
                line.amount += qty / (self.weight or 1.0) * 100.0
            elif product.material_kind == 'chemical':
                new.line_ids = [Command.create({
                    'product_id': product.id, 'basis': 'gpl', 'amount': qty * 1000.0 / (self.liquor_volume or 1.0)})]
            else:
                new.line_ids = [Command.create({
                    'product_id': product.id, 'basis': 'owf', 'amount': qty / (self.weight or 1.0) * 100.0})]
        return action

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
    stage_id = fields.Many2one(
        'textile.lab.process.stage', string='Stage', ondelete='restrict',
        default=lambda self: self.env.ref('textile_lab.stage_dyeing', raise_if_not_found=False))
    material_kind = fields.Selection(related='product_id.material_kind')
    quantity = fields.Float(string='Quantity (kg)', digits=(16, 4), compute='_compute_quantity', store=True)

    @api.depends('basis', 'amount', 'batch_id.weight', 'batch_id.liquor_volume',
                 'batch_id.lab_to_bulk_factor', 'product_id.material_kind')
    def _compute_quantity(self):
        for line in self:
            if line.basis == 'owf':
                qty = line.batch_id.weight * line.amount / 100.0
            else:
                qty = line.batch_id.liquor_volume * line.amount / 1000.0
            if line.product_id.material_kind == 'dye':
                qty *= line.batch_id.lab_to_bulk_factor or 1.0
            line.quantity = qty
