# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

_ACTION_FIELDS = frozenset({
    'capa_id', 'occurrence_no', 'state', 'outcome', 'completed_by',
    'completed_on', 'deviation_id', 'superseded', 'superseded_on',
    'production_id', 'picking_id', 'trigger_check_id',
})
_PENDING_FIELDS = frozenset({'finding', 'owner_id', 'due_date'})


class TextileCapaCheck(models.Model):
    """One occurrence of a recurring check established by a Preventive CAPA."""

    _name = 'textile.capa.check'
    _description = 'Preventive CAPA Surveillance Check'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'textile.capa.mixin']
    _order = 'due_date, occurrence_no, id'
    _check_company_auto = True

    name = fields.Char(
        string='Check Reference',
        compute='_compute_name',
        store=True,
    )
    capa_id = fields.Many2one(
        comodel_name='textile.capa',
        string='Preventive CAPA',
        required=True,
        ondelete='cascade',
        index=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        related='capa_id.company_id',
        store=True,
        readonly=True,
        index=True,
    )
    occurrence_no = fields.Integer(
        string='Occurrence',
        default=1,
    )
    trigger_type = fields.Selection(
        related='capa_id.trigger_type',
        string='Trigger',
        store=True,
    )
    owner_id = fields.Many2one(
        comodel_name='res.users',
        string='Owner',
        required=True,
        tracking=True,
        check_company=True,
    )
    due_date = fields.Date(
        string='Due Date',
        required=True,
        tracking=True,
    )
    production_id = fields.Many2one(
        comodel_name='mrp.production',
        string='Manufacturing Order',
        ondelete='cascade',
        index=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Transfer / Receipt',
        ondelete='cascade',
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        compute='_compute_product_id',
        store=True,
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        compute='_compute_lot_id',
        store=True,
    )
    trigger_check_id = fields.Many2one(
        comodel_name='textile.quality.check',
        string='Raised By Quality Check',
        ondelete='set null',
        index=True,
        readonly=True,
        copy=False,
    )
    observed_test = fields.Char(
        string='Check Observed',
        compute='_compute_observed_test',
    )
    observed_result = fields.Selection(
        selection=[
            ('pass', 'Pass'),
            ('fail', 'Fail'),
        ],
        string='Observed Result',
        compute='_compute_observed_test',
    )
    superseded = fields.Boolean(
        string='Superseded',
        copy=False,
        readonly=True,
        tracking=True,
    )
    superseded_on = fields.Datetime(
        string='Superseded On',
        copy=False,
        readonly=True,
    )
    surveillance_check_ids = fields.One2many(
        comodel_name='textile.quality.check',
        inverse_name='capa_check_id',
        string='Surveillance Quality Checks',
    )
    surveillance_check_count = fields.Integer(
        string='Surveillance Check Count',
        compute='_compute_surveillance_check_count',
    )
    state = fields.Selection(
        selection=[
            ('pending', 'Pending'),
            ('done', 'Completed'),
            ('not_applicable', 'Not Applicable'),
        ],
        string='Status',
        default='pending',
        required=True,
        copy=False,
        tracking=True,
    )
    outcome = fields.Selection(
        selection=[
            ('ok', 'No Finding'),
            ('finding', 'Finding Raised'),
        ],
        string='Outcome',
        copy=False,
        tracking=True,
    )
    finding = fields.Text(
        string='What Was Found',
    )
    completed_by = fields.Many2one(
        comodel_name='res.users',
        string='Completed By',
        copy=False,
        readonly=True,
        tracking=True,
    )
    completed_on = fields.Datetime(
        string='Completed On',
        copy=False,
        readonly=True,
        tracking=True,
    )
    deviation_id = fields.Many2one(
        comodel_name='textile.deviation',
        string='Deviation Raised',
        copy=False,
        readonly=True,
        ondelete='set null',
    )
    is_overdue = fields.Boolean(
        string='Overdue',
        compute='_compute_is_overdue',
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            closed = _ACTION_FIELDS - {'capa_id', 'occurrence_no', 'production_id', 'picking_id', 'state'}
            for vals in vals_list:
                if vals.get('state', 'pending') != 'pending' or any(vals.get(fname) for fname in closed):
                    raise UserError(self.env._(
                        'A preventive check starts pending and is completed using its own buttons.'
                    ))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if _ACTION_FIELDS & set(vals):
                raise UserError(self.env._(
                    'The status, outcome, and origin of a preventive check are set only by its own buttons.'
                ))
            if _PENDING_FIELDS & set(vals):
                self._assert_pending()
        return super().write(vals)

    @api.depends('capa_id.name', 'occurrence_no')
    def _compute_name(self):
        for rec in self:
            capa_name = rec.capa_id.name or self.env._('New')
            rec.name = '%s / #%s' % (capa_name, rec.occurrence_no or 1)

    @api.depends('trigger_check_id', 'trigger_check_id.quality_state', 'trigger_check_id.title')
    def _compute_observed_test(self):
        for rec in self:
            qc = rec.trigger_check_id
            rec.observed_test = qc._textile_surveillance_label() if qc else False
            rec.observed_result = {
                'pass': 'pass',
                'fail': 'fail',
            }.get(qc.quality_state, False) if qc else False

    @api.depends('trigger_check_id.product_id', 'production_id.product_id', 'capa_id.scope_product_ids')
    def _compute_product_id(self):
        for rec in self:
            scope_products = rec.capa_id.scope_product_ids
            rec.product_id = (
                rec.trigger_check_id.product_id
                or rec.production_id.product_id
                or (scope_products.product_variant_id[:1] if len(scope_products) == 1 else False)
            )

    @api.depends('trigger_check_id.lot_line_id', 'trigger_check_id.lot_ids', 'production_id.lot_producing_ids')
    def _compute_lot_id(self):
        for rec in self:
            qc = rec.trigger_check_id
            rec.lot_id = (
                (qc.lot_line_id or qc.lot_ids[:1]) if qc else False
            ) or rec.production_id.lot_producing_ids[:1]

    @api.depends('state', 'due_date')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.is_overdue = bool(rec.state == 'pending' and rec.due_date and rec.due_date < today)

    @api.depends('surveillance_check_ids')
    def _compute_surveillance_check_count(self):
        for rec in self:
            rec.surveillance_check_count = len(rec.surveillance_check_ids)

    def _check_check_owner(self):
        if self.env.su:
            return
        for rec in self:
            if self.env.user == rec.owner_id:
                continue
            if self.env.user.has_group('textile_quality.group_textile_qc_manager'):
                continue
            if self.env.user.has_group('base.group_system'):
                continue
            raise UserError(self.env._(
                'Check %(check)s is owned by %(owner)s. Only the owner, a Quality Manager, '
                'or an administrator can complete it.',
                check=rec.name,
                owner=rec.owner_id.display_name,
            ))

    def _assert_pending(self):
        for rec in self:
            if rec.state != 'pending':
                raise UserError(self.env._('Check %s has already been closed out.', rec.name))

    def _void_cancelled_checks(self, reason_message):
        """Void pending checks linked to cancelled origin records."""
        pending = self.filtered(lambda c: c.state == 'pending')
        if pending:
            pending.sudo().write({
                'state': 'not_applicable',
                'finding': reason_message,
                'completed_by': self.env.user.id,
                'completed_on': fields.Datetime.now(),
            })

    @api.model
    def _populate_surveillance_stats(self, records, check_field):
        """Populate surveillance CAPA references, count, and summary on origin records."""
        for rec in records:
            checks = getattr(rec, check_field)
            capas = checks.mapped('capa_id')
            rec.textile_surveillance_capa_ids = capas
            rec.textile_surveillance_count = len(checks)
            if capas:
                rec.textile_surveillance_reason = self.env._(
                    'Under preventive surveillance: %s',
                    ', '.join('%s (%s)' % (c.name, c.scope_summary or '') for c in capas),
                )
            else:
                rec.textile_surveillance_reason = ''

    def action_record_ok(self):
        """Close the occurrence with no finding."""
        self._check_check_owner()
        self._assert_pending()
        for rec in self:
            if not rec.finding:
                raise UserError(self.env._(
                    'Record what was checked before completing check %s.', rec.name
                ))
            rec.sudo().write({
                'state': 'done',
                'outcome': 'ok',
                'completed_by': self.env.user.id,
                'completed_on': fields.Datetime.now(),
            })
            rec.sudo().message_post(
                author_id=self.env.user.partner_id.id,
                body=self.env._('Check completed by %s — no finding.', self.env.user.display_name),
            )
            rec.capa_id.sudo().message_post(
                author_id=self.env.user.partner_id.id,
                body=self.env._('Preventive check %s completed with no finding.', rec.name),
            )

    def action_raise_finding(self):
        """Close the occurrence as Finding Raised and open a new Deviation."""
        self._check_check_owner()
        self._assert_pending()
        for rec in self:
            if not rec.finding:
                raise UserError(self.env._(
                    'Describe the finding before raising a deviation from check %s.', rec.name
                ))
            stage = 'qc'
            if rec.trigger_check_id:
                stage = rec.trigger_check_id._infer_deviation_stage()
            elif rec.production_id:
                prod_type = getattr(rec.production_id, 'production_type', False)
                stage = prod_type if prod_type in ('spinning', 'weaving', 'knitting', 'dyeing') else 'qc'
            elif rec.picking_id:
                stage = 'incoming' if rec.picking_id.picking_type_code == 'incoming' else (
                    'packaging' if rec.picking_id.picking_type_code == 'outgoing' else 'qc'
                )
            deviation = self.env['textile.deviation'].sudo().create({
                'company_id': rec.company_id.id,
                'production_id': rec.production_id.id or False,
                'picking_id': rec.picking_id.id or False,
                'product_id': rec.product_id.id or False,
                'lot_id': rec.lot_id.id or False,
                'stage': stage,
                'classification': 'major',
                'description': self.env._(
                    'Raised by preventive surveillance check %(check)s under CAPA %(capa)s.\n\nFinding: %(finding)s',
                    check=rec.name,
                    capa=rec.capa_id.name,
                    finding=rec.finding,
                ),
                'source_capa_id': rec.capa_id.id,
                'source_capa_check_id': rec.id,
            })
            rec.sudo().write({
                'state': 'done',
                'outcome': 'finding',
                'deviation_id': deviation.id,
                'completed_by': self.env.user.id,
                'completed_on': fields.Datetime.now(),
            })
            rec.sudo().message_post(
                author_id=self.env.user.partner_id.id,
                body=self.env._('Finding recorded — deviation %s raised.', deviation.name),
            )
            rec.capa_id.sudo().message_post(
                author_id=self.env.user.partner_id.id,
                body=self.env._(
                    'Preventive check %(check)s raised a finding. Deviation %(dev)s opened.',
                    check=rec.name,
                    dev=deviation.name,
                ),
            )

    def action_not_applicable(self):
        """Void a check that cannot be performed with a stated reason."""
        self._check_check_owner()
        self._assert_pending()
        for rec in self:
            if not rec.finding:
                raise UserError(self.env._(
                    'Give a reason before marking check %s not applicable.', rec.name
                ))
            rec.sudo().write({
                'state': 'not_applicable',
                'completed_by': self.env.user.id,
                'completed_on': fields.Datetime.now(),
            })
            rec.sudo().message_post(
                author_id=self.env.user.partner_id.id,
                body=self.env._('Check marked not applicable by %s.', self.env.user.display_name),
            )

    def action_create_surveillance_check(self):
        """Raise a Quality Check in the inspector's queue for this surveillance occurrence."""
        self.ensure_one()
        self._check_qc_manager(self.env._('Only a Quality Manager can raise a surveillance Quality Check.'))
        product = self.product_id or self.production_id.product_id
        if not product:
            raise UserError(self.env._(
                'No product is in scope for check %s, so no Quality Check can be raised.', self.name
            ))
        team = self.env['textile.quality.team'].search(
            ['|', ('company_id', '=', self.company_id.id), ('company_id', '=', False)],
            order='sequence, id',
            limit=1,
        )
        qc = self.env['textile.quality.check'].sudo().create({
            'title': self.env._('Surveillance Check (%s)', self.name),
            'company_id': self.company_id.id,
            'team_id': team.id,
            'product_id': product.id,
            'lot_ids': [Command.set(self.lot_id.ids)] if self.lot_id else False,
            'production_id': self.production_id.id or False,
            'picking_id': self.picking_id.id or False,
            'capa_check_id': self.id,
        })
        self.message_post(body=self.env._('Surveillance Quality Check %s raised.', qc.name))
        return self._open_record_action(
            self.env._('Surveillance Quality Check'),
            'textile.quality.check',
            res_id=qc.id,
        )

    def action_view_deviation(self):
        self.ensure_one()
        return self._open_record_action(
            self.env._('Deviation'),
            'textile.deviation',
            res_id=self.deviation_id.id,
        )

    def action_view_surveillance_checks(self):
        self.ensure_one()
        return self._open_record_action(
            self.env._('Surveillance Quality Checks'),
            'textile.quality.check',
            domain=[('capa_check_id', '=', self.id)],
        )
