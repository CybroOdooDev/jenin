# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class TextileQualityAlert(models.Model):
    _name = 'textile.quality.alert'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Quality Alert'
    _order = 'priority desc, id desc'

    @api.model
    def _default_stage_id(self):
        return self.env['textile.quality.alert.stage'].search([], order='sequence, id', limit=1)

    @api.model
    def _default_team_id(self):
        return self.env['textile.quality.team'].search(
            ['|', ('company_id', '=', self.env.company.id), ('company_id', '=', False)],
            order='sequence, id',
            limit=1,
        )

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        return self.env['textile.quality.alert.stage'].search([], order='sequence, id')

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    title = fields.Char(string='Title', required=True, tracking=True)
    active = fields.Boolean(string='Active', default=True)
    stage_id = fields.Many2one(
        'textile.quality.alert.stage',
        string='Stage',
        default=_default_stage_id,
        group_expand='_read_group_stage_ids',
        tracking=True,
        index=True,
    )
    stage_done = fields.Boolean(related='stage_id.done', readonly=True)
    kanban_state = fields.Selection(
        selection=[
            ('normal', 'In Progress'),
            ('done', 'Ready for Next Stage'),
            ('blocked', 'Blocked'),
        ],
        string='Kanban State',
        default='normal',
        required=True,
        tracking=True,
    )
    priority = fields.Selection(
        selection=[
            ('0', 'Low'),
            ('1', 'Normal'),
            ('2', 'High'),
            ('3', 'Critical'),
        ],
        string='Priority',
        default='1',
        tracking=True,
    )
    color = fields.Integer(string='Color Index', default=0)

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    team_id = fields.Many2one(
        'textile.quality.team',
        string='Quality Team',
        required=True,
        default=_default_team_id,
        tracking=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Assigned To',
        default=lambda self: self.env.user,
        tracking=True,
        check_company=True,
    )
    reason_id = fields.Many2one('textile.quality.reason', string='Root Cause', tracking=True)
    tag_ids = fields.Many2many(
        'textile.quality.tag',
        'textile_quality_alert_tag_rel',
        'alert_id',
        'tag_id',
        string='Tags',
    )

    product_id = fields.Many2one('product.product', string='Product', check_company=True, tracking=True)
    product_tmpl_id = fields.Many2one(
        'product.template',
        related='product_id.product_tmpl_id',
        store=True,
        readonly=True,
    )
    lot_id = fields.Many2one('stock.lot', string='Lot / Batch', check_company=True)
    partner_id = fields.Many2one('res.partner', string='Partner / Vendor', check_company=True)
    purchase_id = fields.Many2one('purchase.order', string='Purchase Order', check_company=True)
    picking_id = fields.Many2one('stock.picking', string='Transfer', check_company=True)
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', check_company=True)
    workcenter_id = fields.Many2one('mrp.workcenter', string='Work Center / Machine', check_company=True)
    check_id = fields.Many2one('textile.quality.check', string='Quality Check', check_company=True)
    material_qc_id = fields.Many2one('textile.material.qc', string='QC Centre Batch', check_company=True)

    date_assign = fields.Datetime(string='Date Assigned', default=fields.Datetime.now, copy=False)
    date_close = fields.Datetime(string='Date Closed', readonly=True, copy=False)

    description = fields.Text(string='Problem Description')
    action_corrective = fields.Text(string='Corrective Action')
    action_preventive = fields.Text(string='Preventive Action (CAPA)')

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = Sequence.next_by_code('textile.quality.alert') or _('New')
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if 'stage_id' in vals:
            for alert in self:
                if alert.stage_id.done and not alert.date_close:
                    alert.date_close = fields.Datetime.now()
                elif not alert.stage_id.done and alert.date_close:
                    alert.date_close = False
        return res

    def action_assign_to_me(self):
        self.write({'user_id': self.env.user.id, 'date_assign': fields.Datetime.now()})

    def action_mark_resolved(self):
        done_stage = self.env['textile.quality.alert.stage'].search(
            [('done', '=', True)],
            order='sequence, id',
            limit=1,
        )
        if done_stage:
            self.write({'stage_id': done_stage.id})

