# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

from .textile_colour import delta_e_2000, hex_to_lab
from .textile_fastness import STANDARD_TESTS
from .textile_log import blocked

_logger = logging.getLogger(__name__)


class TextileLabDip(models.Model):
    _name = 'textile.lab.dip'
    _description = 'Lab Dip Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default='New', copy=False, readonly=True)
    flow_type = fields.Selection(
        [('own', 'Own Production'), ('buyer', 'Buyer Sample')], string='Flow', default='own',
        required=True, copy=False, tracking=True,
        help="Own Production: shade developed by the lab for internal use.\n"
             "Buyer Sample: sample requested by a buyer; follows the standard check, sample dyeing "
             "and buyer approval steps.")
    partner_id = fields.Many2one(
        'res.partner', string='Buyer', domain="[('is_customer', '=', True)]", tracking=True)
    buyer_reference = fields.Char(string="Buyer's Reference", help="Shade name or number on the buyer's sample.")
    date_received = fields.Date(string='Sample Received On', default=fields.Date.context_today)
    target_hex = fields.Char(string='Sample Colour', default='#FFFFFF', help="Colour read from the buyer's sample.")
    standard_recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Inventory Reference', tracking=True, domain="[('state', '=', 'approved')]",
        help="Approved standard recipe (shade on a fabric) the buyer's sample was compared with.")
    standard_shade_id = fields.Many2one(related='standard_recipe_id.shade_id', string='Reference Shade')
    standard_result = fields.Selection(
        [('matched', 'Matched'), ('not_matched', 'Not Matched')], string='Standard Check', copy=False, tracking=True)
    pantone_ref = fields.Char(string='Pantone / Colour Reference')
    shade_depth_id = fields.Many2one('textile.lab.shade.depth', string='Shade Depth', tracking=True)
    substrate_id = fields.Many2one('textile.lab.substrate', string='Substrate', tracking=True)
    target_l = fields.Float(string='L*', digits=(6, 2))
    target_a = fields.Float(string='a*', digits=(6, 2))
    target_b = fields.Float(string='b*', digits=(6, 2))
    fastness_ids = fields.One2many('textile.lab.fastness', 'dip_id', string='Fastness and Metamerism')
    delta_e = fields.Float(
        string='Delta E', digits=(16, 2), compute='_compute_standard_check',
        help="CIEDE2000 colour difference between the sample colour and the inventory reference. "
             "Below about 2 is usually accepted.")
    fabric_match = fields.Selection(
        [('same', 'Same Fabric'), ('different', 'Different Fabric'), ('unknown', 'Unknown')],
        string='Fabric Check', compute='_compute_standard_check')
    standard_hint = fields.Char(string='Suggestion', compute='_compute_standard_check')
    above_threshold = fields.Boolean(compute='_compute_standard_check')
    shade_id = fields.Many2one('textile.shade', tracking=True)
    fabric_product_id = fields.Many2one(
        'product.product', string='Base Fabric', tracking=True, domain=[('is_material', '=', True)])
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda self: self.env.user, tracking=True)
    date_requested = fields.Date(default=fields.Date.context_today)
    date_due = fields.Date(string='Due Date', tracking=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('standard_check', 'Standard Check'), ('recipe_creation', 'Recipe Creation'),
         ('recipe_approved', 'Recipe Approved'), ('in_progress', 'In Progress'),
         ('submitted', 'Submitted'), ('sent', 'Sent to Buyer'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Requested Recipe', copy=False, readonly=True, tracking=True,
        help="Draft recipe created for this dip when no standard matched. A lab user completes and approves it.")
    attempt_ids = fields.One2many('textile.lab.dip.attempt', 'dip_id', string='Attempts')
    approved_attempt_id = fields.Many2one(
        'textile.lab.dip.attempt', string='Approved Attempt', copy=False, tracking=True,
        domain="[('dip_id', '=', id), ('result', '=', 'pass')]")
    attempt_count = fields.Integer(compute='_compute_attempt_count')
    notes = fields.Text()

    @api.depends('attempt_ids')
    def _compute_attempt_count(self):
        for dip in self:
            dip.attempt_count = len(dip.attempt_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('textile.lab.dip') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        if 'state' in vals:
            for dip in self:
                _logger.info("Lab dip %s: %s -> %s (uid %s)", dip.name, dip.state, vals['state'], self.env.uid)
        return super().write(vals)

    def _target_colour(self):
        """Colour attempts are measured against: the buyer's sample, or the shade for own production."""
        self.ensure_one()
        if self.flow_type == 'buyer' and self.target_hex:
            return self.target_hex
        return self.shade_id.hex_code or self.target_hex

    def action_add_standard_tests(self):
        """Add the usual fastness and metamerism tests that are not on the dip yet."""
        for dip in self:
            existing = dip.fastness_ids.mapped('test')
            dip.fastness_ids = [(0, 0, {'test': test, 'required_grade': grade})
                                for test, grade in STANDARD_TESTS if test not in existing]

    def _check_fastness(self):
        for dip in self:
            open_tests = dip.fastness_ids.filtered(lambda t: t.required and t.result != 'pass')
            if open_tests:
                labels = dict(open_tests._fields['test'].selection)
                raise blocked(self, self.env._(
                    "'%(dip)s' still has fastness or metamerism tests that are not passed: %(tests)s.",
                    dip=dip.name, tests=', '.join(labels[t.test] for t in open_tests)))

    def _delta_e_threshold(self):
        return self.env['ir.config_parameter'].sudo().get_float('textile_lab.delta_e_threshold', 2.0)

    def _delta_e_to(self, recipe):
        """Delta E between this dip's sample colour and a recipe's shade, or None if a colour is invalid."""
        self.ensure_one()
        sample, standard = hex_to_lab(self.target_hex), hex_to_lab(recipe.shade_id.hex_code)
        if not sample or not standard:
            return None
        return delta_e_2000(sample, standard)

    def _fabric_status(self, recipe):
        """Compare the dip's base fabric with the fabric the recipe was developed on."""
        self.ensure_one()
        if not self.fabric_product_id or not recipe.fabric_product_id:
            return 'unknown'
        return 'same' if recipe.fabric_product_id == self.fabric_product_id else 'different'

    def _standard_hint(self, delta, fabric, threshold):
        if fabric == 'different':
            return self.env._("Different fabric: the reference recipe was made on another fabric. Suggest Not Matched.")
        if delta <= threshold:
            return self.env._("Delta E %(d).2f is within %(t).1f. Suggest Matched.", d=delta, t=threshold)
        return self.env._("Delta E %(d).2f is above %(t).1f. Suggest Not Matched.", d=delta, t=threshold)

    @api.depends('target_hex', 'standard_recipe_id', 'fabric_product_id', 'standard_recipe_id.shade_id.hex_code',
                 'standard_recipe_id.fabric_product_id')
    def _compute_standard_check(self):
        threshold = self._delta_e_threshold()
        for dip in self:
            recipe = dip.standard_recipe_id
            dip.delta_e = 0.0
            dip.fabric_match = False
            dip.standard_hint = False
            dip.above_threshold = False
            if not recipe:
                continue
            delta = dip._delta_e_to(recipe)
            dip.fabric_match = dip._fabric_status(recipe)
            if delta is None:
                dip.standard_hint = self.env._("Invalid colour code; compare manually.")
                continue
            dip.delta_e = delta
            dip.above_threshold = delta > threshold
            dip.standard_hint = dip._standard_hint(delta, dip.fabric_match, threshold)

    def _find_closest_standard(self):
        """Approved recipe closest in colour, only if within the accepted Delta E; the fabric breaks ties."""
        self.ensure_one()
        threshold = self._delta_e_threshold()
        best = None
        for recipe in self.env['textile.lab.recipe'].search([('state', '=', 'approved')]):
            delta = self._delta_e_to(recipe)
            if delta is None:
                continue
            if delta > threshold:
                continue
            status = self._fabric_status(recipe)
            key = (round(delta, 2), 0 if status == 'same' else 1 if status == 'unknown' else 2)
            if best is None or key < best[0]:
                best = (key, recipe)
        return best[1] if best else self.env['textile.lab.recipe']

    @api.constrains('flow_type', 'partner_id')
    def _check_buyer(self):
        for dip in self:
            if dip.flow_type == 'buyer' and not dip.partner_id:
                raise blocked(self, self.env._("A buyer sample needs a buyer."))

    def _check_manager(self):
        if not self.env.user.has_group('textile_lab.group_textile_lab_manager'):
            raise blocked(self, self.env._("Only a Lab Manager can do this."))

    def action_start(self):
        """Own production: start lab work. Buyer sample: start the standard check."""
        for dip in self:
            if dip.flow_type == 'own':
                if not dip.shade_id:
                    raise blocked(self, self.env._("Select the shade for '%s' first.", dip.name))
                dip.state = 'in_progress'
            else:
                if not dip.fabric_product_id:
                    raise blocked(self, self.env._("Select the base fabric of '%s' before the standard check.", dip.name))
                if not hex_to_lab(dip.target_hex):
                    raise blocked(self, self.env._("Enter a valid sample colour code (e.g. #1F3A93) for '%s'.", dip.name))
                dip.write({'state': 'standard_check', 'standard_recipe_id': dip._find_closest_standard().id})
                if len(self) == 1:
                    return dip.action_open_standard_check()

    def action_open_standard_check(self):
        """Pop-up listing similar colours and fabrics, to compare against the buyer's sample."""
        self.ensure_one()
        return self.env['textile.standard.check'].create_for_dip(self)

    def action_standard_matched(self):
        """The buyer's sample matches an existing standard: reuse its approved recipe."""
        for dip in self:
            recipe = dip.standard_recipe_id
            if not recipe:
                raise blocked(self, self.env._(
                    "Select an inventory reference with an approved recipe, or choose Not Matched."))
            if dip._fabric_status(recipe) == 'different':
                raise blocked(self, self.env._(
                    "The reference recipe was developed on a different fabric than '%s'. "
                    "Choose Not Matched, or change the base fabric.", dip.fabric_product_id.display_name))
            dip.write({
                'shade_id': recipe.shade_id.id, 'standard_result': 'matched', 'state': 'in_progress',
                'attempt_ids': [(0, 0, {
                    'recipe_id': recipe.id,
                    'date': fields.Date.context_today(dip),
                    'result': 'pass',
                    'measured_hex': recipe.shade_id.hex_code,
                    'remarks': self.env._("Existing standard recipe %s", recipe.display_name),
                })],
            })

    def action_standard_not_matched(self):
        """No standard matches: create a new shade from the sample colour; a recipe is requested next."""
        for dip in self:
            if not dip.shade_id:
                dip.shade_id = self.env['textile.shade'].create({
                    'name': dip.buyer_reference or dip.name,
                    'hex_code': dip.target_hex or '#FFFFFF',
                    'partner_id': dip.partner_id.id,
                })
            dip.standard_result = 'not_matched'

    def action_create_recipe(self):
        """Request a new recipe: a draft is created for the shade and then completed and approved."""
        self.ensure_one()
        if not self.shade_id or self.standard_result != 'not_matched':
            raise blocked(self, self.env._("Mark the standard check as Not Matched first, so the shade exists."))
        recipe = self.env['textile.lab.recipe'].create({
            'shade_id': self.shade_id.id,
            'fabric_product_id': self.fabric_product_id.id,
            'substrate_id': self.substrate_id.id,
            'shade_depth_id': self.shade_depth_id.id,
            'notes': self.env._("Requested by lab dip %(dip)s for shade code %(hex)s.",
                                dip=self.name, hex=self.shade_id.hex_code),
        })
        self.write({'recipe_id': recipe.id, 'state': 'recipe_creation'})
        self.message_post(body=self.env._("Recipe %s requested; waiting for the recipe to be completed and approved.", recipe.display_name))
        return True

    def action_start_dyeing(self):
        """The requested recipe is approved: first sample attempt, then continue the normal process."""
        for dip in self:
            if not dip.recipe_id or dip.recipe_id.state != 'approved':
                raise blocked(self, self.env._("The requested recipe of '%s' is not approved yet.", dip.name))
            dip.write({
                'state': 'in_progress',
                'attempt_ids': [(0, 0, {'recipe_id': dip.recipe_id.id})],
            })

    def action_submit(self):
        for dip in self:
            if not dip.attempt_ids:
                raise blocked(self, self.env._("Add at least one attempt to '%s' before submitting.", dip.name))
        self.write({'state': 'submitted'})

    def _passed_attempt(self):
        self.ensure_one()
        attempt = self.approved_attempt_id or self.attempt_ids.filtered(lambda a: a.result == 'pass')[-1:]
        if not attempt or attempt.result != 'pass':
            raise blocked(self, self.env._("Mark an attempt as Passed first for '%s'.", self.name))
        return attempt

    def _do_approve(self):
        self._check_fastness()
        for dip in self:
            attempt = dip._passed_attempt()
            dip.approved_attempt_id = attempt
            if attempt.recipe_id:
                attempt.recipe_id.action_approve()
                if dip.flow_type == 'buyer':
                    attempt.recipe_id.write({
                        'buyer_id': dip.partner_id.id, 'buyer_approved_on': fields.Date.context_today(dip)})
            dip.state = 'approved'

    def action_approve(self):
        """Own production: the Lab Manager approves the lab dip."""
        self._check_manager()
        self._do_approve()
        return True

    def action_send_to_buyer(self):
        """Buyer sample: the standard and sample were compared and passed; send the sample to the buyer."""
        self._check_manager()
        self._check_fastness()
        for dip in self:
            dip.approved_attempt_id = dip._passed_attempt()
        self.write({'state': 'sent'})
        return True

    def action_buyer_approve(self):
        self._check_manager()
        self._do_approve()
        return True

    def action_buyer_reject(self):
        """The buyer rejected the sample: go back to recipe correction with a new attempt."""
        self._check_manager()
        self.write({'state': 'in_progress', 'approved_attempt_id': False})
        for dip in self:
            dip.message_post(body=self.env._("Buyer rejected the sample. Add a new attempt with a corrected recipe."))
        return True

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft', 'approved_attempt_id': False, 'standard_result': False, 'recipe_id': False})


class TextileLabDipAttempt(models.Model):
    _name = 'textile.lab.dip.attempt'
    _description = 'Lab Dip Attempt'
    _order = 'dip_id, number'

    dip_id = fields.Many2one('textile.lab.dip', required=True, ondelete='cascade')
    number = fields.Integer(compute='_compute_number', store=True, readonly=False)
    recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Recipe', domain="[('shade_id', '=', parent.shade_id)]")
    date = fields.Date(default=fields.Date.context_today)
    result = fields.Selection(
        [('pending', 'Pending'), ('pass', 'Passed'), ('fail', 'Failed')], default='pending', required=True)
    remarks = fields.Char()
    image = fields.Image(string='Photo', max_width=1024, max_height=1024)
    measured_hex = fields.Char(string='Measured Colour', help="Colour of the dyed lab dip, read after the trial.")
    delta_e = fields.Float(string='Delta E', digits=(16, 2), compute='_compute_delta_e')
    within_tolerance = fields.Boolean(compute='_compute_delta_e')
    correction_note = fields.Char(
        string='Correction', help="What to change next, e.g. too red: reduce red or add a green-shifting dye.")

    def _delta_for(self, measured_hex):
        self.ensure_one()
        measured, target = hex_to_lab(measured_hex), hex_to_lab(self.dip_id._target_colour())
        return delta_e_2000(measured, target) if measured and target else None

    @api.depends('measured_hex', 'dip_id.target_hex', 'dip_id.shade_id.hex_code', 'dip_id.flow_type')
    def _compute_delta_e(self):
        threshold = self.dip_id._delta_e_threshold() if self else 2.0
        for attempt in self:
            delta = attempt._delta_for(attempt.measured_hex)
            attempt.delta_e = delta or 0.0
            attempt.within_tolerance = delta is not None and delta <= threshold

    @api.onchange('measured_hex')
    def _onchange_measured_hex(self):
        if self.result == 'pending':
            delta = self._delta_for(self.measured_hex)
            if delta is not None:
                self.result = 'pass' if delta <= self.dip_id._delta_e_threshold() else 'fail'

    @api.depends('dip_id')
    def _compute_number(self):
        for attempt in self:
            siblings = attempt.dip_id.attempt_ids.filtered(lambda a: a.id != attempt.id and a.number)
            attempt.number = max(siblings.mapped('number'), default=0) + 1
