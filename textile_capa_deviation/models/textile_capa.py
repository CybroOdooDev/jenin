# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

# Default number of surveillance cycles offered for each preventive trigger.
_DEFAULT_CYCLES = {
    'batch': 5,
    'time': 2,
}


class TextileCapa(models.Model):
    """Corrective and Preventive Action (CAPA) linked to an originating Deviation."""

    _name = 'textile.capa'
    _description = 'Textile CAPA'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'textile.capa.mixin']
    _order = 'name desc'
    _check_company_auto = True

    name = fields.Char(
        string='CAPA Number',
        default='New',
        copy=False,
        readonly=True,
        tracking=True,
    )
    deviation_id = fields.Many2one(
        comodel_name='textile.deviation',
        string='Source Deviation',
        required=True,
        ondelete='restrict',
        index=True,
        tracking=True,
        check_company=True,
        help='Every CAPA must originate from a Deviation.',
    )
    deviation_count = fields.Integer(
        string='Deviations',
        compute='_compute_deviation_count',
    )
    capa_type = fields.Selection(
        selection=[
            ('corrective', 'Corrective'),
            ('preventive', 'Preventive'),
        ],
        string='CAPA Type',
        required=True,
        default='corrective',
        tracking=True,
    )
    root_cause = fields.Text(
        string='Root Cause',
        compute='_compute_root_cause',
        store=True,
        readonly=False,
        help='Inherited from the source deviation; edit here to override.',
    )
    root_cause_overridden = fields.Boolean(
        string='Root Cause Overridden',
        copy=False,
        tracking=True,
    )
    action_plan = fields.Text(
        string='Action Plan',
        help='What will be done, by whom, and by when.',
    )
    plan_summary = fields.Char(
        string='Plan',
        compute='_compute_plan_summary',
    )
    effectiveness_check = fields.Text(
        string='Effectiveness Evidence',
        compute='_compute_effectiveness_check',
    )
    effectiveness_conclusion = fields.Char(
        string='QA Conclusion',
        tracking=True,
        help='Summary statement from Quality Management confirming effectiveness.',
    )
    assigned_to = fields.Many2one(
        comodel_name='res.users',
        string='Assigned To',
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
        check_company=True,
    )
    due_date = fields.Date(
        string='Due Date',
        tracking=True,
    )
    status = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('in_progress', 'In Progress'),
            ('verified', 'Verified'),
            ('closed', 'Closed'),
        ],
        string='Status',
        default='open',
        required=True,
        copy=False,
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    # Preventive surveillance scope (filled & enacted when textile_capa_preventive is installed)
    scope_product_ids = fields.Many2many(
        comodel_name='product.template',
        relation='textile_capa_scope_product_rel',
        column1='capa_id',
        column2='product_tmpl_id',
        string='Products',
        tracking=True,
    )
    scope_location_ids = fields.Many2many(
        comodel_name='stock.location',
        relation='textile_capa_scope_location_rel',
        column1='capa_id',
        column2='location_id',
        string='Locations',
        domain="[('usage', '=', 'internal')]",
        tracking=True,
    )
    scope_workcenter_ids = fields.Many2many(
        comodel_name='mrp.workcenter',
        relation='textile_capa_scope_workcenter_rel',
        column1='capa_id',
        column2='workcenter_id',
        string='Work Centers / Machines',
        tracking=True,
    )
    scope_site_wide = fields.Boolean(
        string='Site-Wide',
        compute='_compute_scope_site_wide',
        store=True,
    )
    scope_summary = fields.Char(
        string='Scope',
        compute='_compute_scope_summary',
    )

    # Preventive surveillance schedule
    trigger_type = fields.Selection(
        selection=[
            ('time', 'By Time'),
            ('batch', 'By Quality Check'),
        ],
        string='Check Trigger',
        tracking=True,
    )
    interval_count = fields.Integer(
        string='Every',
        default=3,
    )
    interval_uom = fields.Selection(
        selection=[
            ('day', 'Days'),
            ('week', 'Weeks'),
            ('month', 'Months'),
            ('year', 'Years'),
        ],
        string='Interval Unit',
        default='month',
    )
    cycle_count = fields.Integer(
        string='Checks to Observe',
        default=_DEFAULT_CYCLES['batch'],
    )
    backstop_date = fields.Date(
        string='Backstop Date',
        tracking=True,
    )

    # Preventive control nature
    control_nature = fields.Selection(
        selection=[
            ('campaign', 'Campaign — runs a set number of times'),
            ('permanent', 'Permanent control — continues indefinitely'),
        ],
        string='Control Nature',
        tracking=True,
    )
    review_interval_months = fields.Integer(
        string='Review Every (Months)',
        default=12,
    )
    review_date = fields.Date(
        string='Next Review Date',
        tracking=True,
    )
    handover_owner_id = fields.Many2one(
        comodel_name='res.users',
        string='Control Owner After Closure',
        tracking=True,
        check_company=True,
    )
    handover_notes = fields.Text(
        string='Handover Notes',
    )

    preventive_managed = fields.Boolean(
        string='Preventive Schedule Active',
        compute='_compute_preventive_managed',
    )
    preventive_module_missing = fields.Boolean(
        string='Preventive Module Required',
        compute='_compute_preventive_managed',
    )

    closed_by = fields.Many2one(
        comodel_name='res.users',
        string='Closed By',
        copy=False,
        readonly=True,
        tracking=True,
    )
    closed_on = fields.Datetime(
        string='Closed On',
        copy=False,
        readonly=True,
        tracking=True,
    )

    def _compute_deviation_count(self):
        for rec in self:
            rec.deviation_count = 1 if rec.deviation_id else 0

    @api.depends('deviation_id.root_cause', 'root_cause_overridden')
    def _compute_root_cause(self):
        for rec in self:
            if not rec.root_cause_overridden:
                rec.root_cause = rec.deviation_id.root_cause

    @api.depends('capa_type', 'scope_product_ids', 'scope_location_ids', 'scope_workcenter_ids')
    def _compute_scope_site_wide(self):
        for rec in self:
            rec.scope_site_wide = bool(
                rec.capa_type == 'preventive'
                and not rec.scope_product_ids
                and not rec.scope_location_ids
                and not rec.scope_workcenter_ids
            )

    @api.depends('scope_site_wide', 'scope_product_ids', 'scope_location_ids', 'scope_workcenter_ids', 'company_id')
    def _compute_scope_summary(self):
        for rec in self:
            if rec.capa_type != 'preventive':
                rec.scope_summary = ''
            elif rec.scope_site_wide:
                rec.scope_summary = self.env._(
                    'Site-wide — every check at %s',
                    rec.company_id.display_name or self.env._('this site'),
                )
            else:
                if rec.scope_product_ids:
                    what = self.env._(
                        'on %s (or orders making/consuming it)',
                        self.env._(' or ').join(rec.scope_product_ids.mapped('display_name')),
                    )
                else:
                    what = self.env._('on any material')
                parts = [self.env._('Checks'), what]
                if rec.scope_workcenter_ids:
                    parts.append(self.env._(
                        'on %s',
                        self.env._(' or ').join(rec.scope_workcenter_ids.mapped('display_name')),
                    ))
                if rec.scope_location_ids:
                    parts.append(self.env._(
                        'at %s',
                        self.env._(' or ').join(rec.scope_location_ids.mapped('display_name')),
                    ))
                rec.scope_summary = ' '.join(parts)

    @api.depends(
        'capa_type', 'scope_summary', 'trigger_type', 'cycle_count',
        'interval_count', 'interval_uom', 'backstop_date', 'control_nature',
    )
    def _compute_plan_summary(self):
        for rec in self:
            if rec.capa_type != 'preventive':
                rec.plan_summary = ''
            else:
                rec.plan_summary = self.env._(
                    '%(scope)s; check %(schedule)s.',
                    scope=rec.scope_summary,
                    schedule=rec._schedule_summary() or self.env._('not yet scheduled'),
                )

    @api.depends('capa_type')
    def _compute_preventive_managed(self):
        """Overridden by textile_capa_preventive to run recurring surveillance checks."""
        for rec in self:
            rec.preventive_managed = False
            rec.preventive_module_missing = rec.capa_type == 'preventive'

    @api.depends('capa_type')
    def _compute_effectiveness_check(self):
        for rec in self:
            rec.effectiveness_check = self.env._(
                'No recurring checks. State the evidence of effectiveness in the QA conclusion.'
            )

    @api.onchange('capa_type')
    def _onchange_capa_type(self):
        if self.preventive_managed:
            product = self.deviation_id._textile_scope_product() if self.deviation_id else self.env['product.template']
            if not self.scope_product_ids and product:
                self.scope_product_ids = product
            if not self.trigger_type:
                self.trigger_type = 'batch' if product else 'time'
            if not self.control_nature:
                self.control_nature = 'campaign'
        else:
            self.scope_product_ids = False
            self.scope_location_ids = False
            self.scope_workcenter_ids = False
            self.trigger_type = False
            self.control_nature = False

    @api.onchange('trigger_type')
    def _onchange_trigger_type(self):
        if self.trigger_type == 'batch':
            self.control_nature = 'campaign'
        if self.trigger_type in _DEFAULT_CYCLES:
            self.cycle_count = _DEFAULT_CYCLES[self.trigger_type]

    @api.constrains('capa_type', 'trigger_type', 'control_nature')
    def _check_batch_trigger_campaign(self):
        for rec in self:
            if rec.capa_type == 'preventive' and rec.trigger_type == 'batch' and rec.control_nature == 'permanent':
                raise ValidationError(self.env._(
                    'A check-triggered preventive action runs as a campaign over a set number of checks. '
                    'A permanent control must be triggered by time.'
                ))

    def _schedule_summary(self):
        self.ensure_one()
        nature = dict(self._fields['control_nature'].selection).get(self.control_nature, '')
        if self.trigger_type == 'batch':
            return self.env._(
                'on each of the next %(count)s completed quality check(s) in scope, backstop %(date)s (%(nature)s)',
                count=self.cycle_count,
                date=self.backstop_date or self.env._('set on start'),
                nature=nature,
            )
        if self.trigger_type == 'time':
            uom = dict(self._fields['interval_uom'].selection).get(self.interval_uom, '')
            if self.control_nature == 'campaign':
                return self.env._(
                    'every %(count)s %(uom)s, %(cycles)s time(s) (%(nature)s)',
                    count=self.interval_count,
                    uom=uom,
                    cycles=self.cycle_count,
                    nature=nature,
                )
            return self.env._(
                'every %(count)s %(uom)s (%(nature)s)',
                count=self.interval_count,
                uom=uom,
                nature=nature,
            )
        return ''

    def action_view_deviation(self):
        self.ensure_one()
        return self._open_record_action(
            self.env._('Source Deviation'),
            'textile.deviation',
            res_id=self.deviation_id.id,
        )

    def action_follow_deviation_root_cause(self):
        self.write({'root_cause_overridden': False})

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = Sequence.next_by_code('textile.capa') or 'New'
            if vals.get('deviation_id') and not vals.get('company_id'):
                dev = self.env['textile.deviation'].browse(vals['deviation_id'])
                if dev.company_id:
                    vals['company_id'] = dev.company_id.id
        return super().create(vals_list)

    def write(self, vals):
        if 'status' in vals:
            for rec in self:
                if rec.status == 'closed' and vals['status'] != 'closed':
                    raise UserError(self.env._(
                        'CAPA %s is closed and cannot be reopened. Raise a new Deviation linked back to it instead.',
                        rec.name,
                    ))
        if 'root_cause' in vals and 'root_cause_overridden' not in vals:
            for rec in self:
                deviation = (
                    self.env['textile.deviation'].browse(vals['deviation_id'])
                    if 'deviation_id' in vals else rec.deviation_id
                )
                text = (vals['root_cause'] or '').strip()
                overridden = bool(text) and text != (deviation.root_cause or '').strip()
                super(TextileCapa, rec).write(dict(
                    vals,
                    root_cause=vals['root_cause'] if overridden else deviation.root_cause,
                    root_cause_overridden=overridden,
                ))
            return True
        return super().write(vals)

    def action_start(self):
        """Move CAPA from Open to In Progress."""
        self._check_qc_manager(self.env._('Only a Quality Manager can start a CAPA.'))
        for rec in self:
            if rec.status != 'open':
                raise UserError(self.env._('Only Open CAPAs can be started.'))
            rec._textile_check_can_start()
            rec.status = 'in_progress'
            rec.message_post(body=self.env._('CAPA started by %s.', self.env.user.display_name))
            rec._textile_after_start()

    def _textile_check_can_start(self):
        self.ensure_one()
        if self.preventive_module_missing:
            raise UserError(self.env._(
                '%s is a Preventive CAPA. Install the Textile Preventive CAPA module '
                '(textile_capa_preventive) to run preventive surveillance checks, '
                'or change its type to Corrective.',
                self.name,
            ))

    def _textile_after_start(self):
        self.ensure_one()

    def action_verify(self):
        """Mark CAPA Verified once effectiveness evidence is recorded."""
        self._check_qc_manager(self.env._('Only a Quality Manager can verify a CAPA.'))
        for rec in self:
            if rec.status != 'in_progress':
                raise UserError(self.env._('Only In Progress CAPAs can be verified.'))
            if not rec.effectiveness_conclusion:
                raise UserError(self.env._(
                    'Record the QA Conclusion on effectiveness before verifying CAPA %s.',
                    rec.name,
                ))
            rec._textile_check_can_verify()
            rec.status = 'verified'
            rec.message_post(body=self.env._('CAPA verified by %s.', self.env.user.display_name))

    def _textile_check_can_verify(self):
        self.ensure_one()

    def action_close(self):
        """Close a Verified CAPA."""
        self._check_qc_manager(self.env._('Only a Quality Manager can close a CAPA.'))
        for rec in self:
            if rec.status != 'verified':
                raise UserError(self.env._(
                    'Only Verified CAPAs can be closed. CAPA %(capa)s is currently "%(status)s".',
                    capa=rec.name,
                    status=rec.status,
                ))
            if not rec.root_cause:
                raise UserError(self.env._(
                    'Document the Root Cause before closing CAPA %s.', rec.name
                ))
            rec._textile_check_can_close()
            rec.write({
                'status': 'closed',
                'closed_by': self.env.user.id,
                'closed_on': fields.Datetime.now(),
            })
            rec.message_post(body=self.env._(
                'CAPA closed by %s.', self.env.user.display_name
            ))
            rec._textile_after_close()

    def _textile_check_can_close(self):
        self.ensure_one()
        if not self.preventive_managed and not self.action_plan:
            raise UserError(self.env._(
                'Document the Action Plan before closing CAPA %s.', self.name
            ))

    def _textile_after_close(self):
        self.ensure_one()

