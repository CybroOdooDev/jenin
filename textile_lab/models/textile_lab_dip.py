# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class TextileLabDip(models.Model):
    _name = 'textile.lab.dip'
    _description = 'Lab Dip Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default='New', copy=False, readonly=True)
    partner_id = fields.Many2one(
        'res.partner', string='Buyer', required=True, domain="[('is_customer', '=', True)]", tracking=True)
    shade_id = fields.Many2one('textile.shade', required=True, tracking=True)
    fabric_product_id = fields.Many2one('product.product', string='Base Fabric', tracking=True)
    sale_order_line_id = fields.Many2one('sale.order.line', string='Order Line', copy=False)
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda self: self.env.user, tracking=True)
    date_requested = fields.Date(default=fields.Date.context_today)
    date_due = fields.Date(string='Due Date', tracking=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('in_progress', 'In Progress'), ('submitted', 'Submitted'),
         ('approved', 'Approved'), ('rejected', 'Rejected'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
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

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_submit(self):
        for dip in self:
            if not dip.attempt_ids:
                raise UserError(self.env._("Add at least one attempt to '%s' before submitting.", dip.name))
        self.write({'state': 'submitted'})

    def action_approve(self):
        if not self.env.user.has_group('textile_lab.group_textile_lab_manager'):
            raise UserError(self.env._("Only a Lab Manager can approve lab dips."))
        for dip in self:
            attempt = dip.approved_attempt_id or dip.attempt_ids.filtered(
                lambda a: a.result == 'pass')[-1:]
            if not attempt or attempt.result != 'pass':
                raise UserError(self.env._("Mark an attempt as Passed before approving '%s'.", dip.name))
            dip.approved_attempt_id = attempt
            if attempt.recipe_id:
                attempt.recipe_id.action_approve()
            dip.state = 'approved'
        return True

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft', 'approved_attempt_id': False})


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

    @api.depends('dip_id')
    def _compute_number(self):
        for attempt in self:
            siblings = attempt.dip_id.attempt_ids.filtered(lambda a: a.id != attempt.id and a.number)
            attempt.number = max(siblings.mapped('number'), default=0) + 1
