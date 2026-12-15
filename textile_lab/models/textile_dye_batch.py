# -*- coding: utf-8 -*-
from odoo import api, fields, models

from .textile_colour import delta_e_2000, hex_to_lab
from .textile_lab_config import PROCESS_TYPES


class TextileDyeBatch(models.Model):
    """Past dye batches. New dyeing work is done on dyeing orders (mrp.production)."""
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
        [('draft', 'Greige In'), ('preparation', 'Preparation'), ('confirmed', 'Batch Ready'),
         ('dyeing', 'Dyeing / Printing'), ('qc', 'Lab & QC'), ('finishing', 'Finishing'),
         ('done', 'Finished Out'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    process_type = fields.Selection(
        [('dyeing', 'Dyeing'), ('printing', 'Printing')], string='Process', default='dyeing',
        required=True, tracking=True)
    greige_lot_id = fields.Many2one(
        'stock.lot', string='Greige Lot', copy=False, tracking=True,
        domain="[('product_id', '=', input_product_id)]")
    input_tracking = fields.Selection(related='input_product_id.tracking', string='Greige Tracking')
    preparation_ids = fields.One2many(
        'textile.dye.batch.process', 'batch_id', string='Preparation',
        domain=[('process_type', '=', 'preparation')])
    finishing_ids = fields.One2many(
        'textile.dye.batch.process', 'batch_id', string='Finishing',
        domain=[('process_type', '=', 'finishing')])
    qc_hex = fields.Char(string='Measured Colour', copy=False, tracking=True,
                         help="Colour read from the dyed or printed bulk fabric.")
    qc_delta_e = fields.Float(string='Delta E', digits=(16, 2), compute='_compute_qc_delta_e')
    qc_within_tolerance = fields.Boolean(string='Within Tolerance', compute='_compute_qc_delta_e')
    qc_fastness_ids = fields.One2many('textile.lab.fastness', 'batch_id', string='Fastness Tests')
    qc_remarks = fields.Char(string='QC Remarks', copy=False)
    finished_weight = fields.Float(string='Finished Weight (kg)', copy=False, tracking=True)
    process_loss = fields.Float(string='Process Loss (kg)', compute='_compute_process_loss')
    process_loss_percent = fields.Float(string='Process Loss %', digits=(16, 2), compute='_compute_process_loss')
    line_ids = fields.One2many('textile.dye.batch.line', 'batch_id', string='Materials')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', copy=False, readonly=True)
    output_lot_id = fields.Many2one('stock.lot', string='Dyed Lot', copy=False, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    notes = fields.Text()

    _weight_positive = models.Constraint('check(weight > 0)', 'The fabric weight must be greater than zero.')

    @api.depends('qc_hex', 'shade_id.hex_code')
    def _compute_qc_delta_e(self):
        threshold = self.env['textile.lab.dip']._delta_e_threshold()
        for batch in self:
            measured, target = hex_to_lab(batch.qc_hex), hex_to_lab(batch.shade_id.hex_code)
            delta = delta_e_2000(measured, target) if measured and target else None
            batch.qc_delta_e = delta or 0.0
            batch.qc_within_tolerance = delta is not None and delta <= threshold

    @api.depends('weight', 'finished_weight')
    def _compute_process_loss(self):
        for batch in self:
            loss = batch.weight - batch.finished_weight if batch.finished_weight else 0.0
            batch.process_loss = loss
            batch.process_loss_percent = loss / batch.weight * 100.0 if batch.weight else 0.0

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

    def action_open_production(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'mrp.production',
            'res_id': self.production_id.id, 'view_mode': 'form',
        }


class TextileDyeBatchProcess(models.Model):
    _name = 'textile.dye.batch.process'
    _description = 'Dye Batch Preparation / Finishing Step'
    _order = 'sequence, id'

    batch_id = fields.Many2one('textile.dye.batch', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    process_type = fields.Selection(PROCESS_TYPES, required=True)
    process_id = fields.Many2one(
        'textile.lab.process', string='Process', required=True, ondelete='restrict',
        domain="[('process_type', '=', process_type)]")
    done = fields.Boolean()
    done_date = fields.Datetime(string='Done On', compute='_compute_done_date', store=True, readonly=False)
    remarks = fields.Char()

    @api.depends('done')
    def _compute_done_date(self):
        for line in self:
            line.done_date = (line.done_date or fields.Datetime.now()) if line.done else False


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
