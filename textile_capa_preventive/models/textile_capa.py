# -*- coding: utf-8 -*-
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

_DEFAULT_BACKSTOP_MONTHS = 12
_CHECK_REVIEW_DAYS = 7
_INTERVAL_KEYS = {
    'day': 'days',
    'week': 'weeks',
    'month': 'months',
    'year': 'years',
}


class TextileCapa(models.Model):
    """Run scoped preventive CAPA schedules, surveillance checks, and effectiveness gating."""

    _inherit = 'textile.capa'

    backstop_reached = fields.Boolean(
        string='Backstop Reached',
        compute='_compute_schedule_state',
    )
    check_ids = fields.One2many(
        comodel_name='textile.capa.check',
        inverse_name='capa_id',
        string='Recurring Checks',
    )
    check_count = fields.Integer(
        string='Checks',
        compute='_compute_check_counts',
    )
    check_done_count = fields.Integer(
        string='Completed Checks',
        compute='_compute_check_counts',
    )
    check_overdue_count = fields.Integer(
        string='Overdue Checks',
        compute='_compute_check_counts',
    )
    check_finding_count = fields.Integer(
        string='Findings',
        compute='_compute_check_counts',
    )
    next_check_date = fields.Date(
        string='Next Check Due',
        compute='_compute_check_counts',
    )
    planned_check_count = fields.Integer(
        string='Planned Checks',
        compute='_compute_schedule_state',
    )
    schedule_complete = fields.Boolean(
        string='Schedule Complete',
        compute='_compute_schedule_state',
    )
    effectiveness_ready = fields.Boolean(
        string='Effectiveness May Be Declared',
        compute='_compute_schedule_state',
    )
    effectiveness_block_reason = fields.Char(
        string='Why Effectiveness Is Not Yet Declarable',
        compute='_compute_schedule_state',
    )
    restarted_on = fields.Datetime(
        string='Cycle Restarted On',
        copy=False,
        readonly=True,
        tracking=True,
    )

    @api.depends('capa_type')
    def _compute_preventive_managed(self):
        for rec in self:
            rec.preventive_managed = rec.capa_type == 'preventive'
            rec.preventive_module_missing = False

    def _active_checks(self):
        """Return checks belonging to the active cycle (excluding superseded checks)."""
        self.ensure_one()
        checks = self.check_ids.filtered(lambda c: not c.superseded)
        if self.restarted_on:
            checks = checks.filtered(
                lambda c: c.create_date and c.create_date >= self.restarted_on
            )
        return checks

    @api.depends(
        'check_ids', 'check_ids.state', 'check_ids.due_date',
        'check_ids.outcome', 'check_ids.superseded', 'restarted_on',
    )
    def _compute_check_counts(self):
        today = fields.Date.context_today(self)
        for rec in self:
            checks = rec._active_checks()
            done = checks.filtered(lambda c: c.state == 'done')
            pending = checks.filtered(lambda c: c.state == 'pending')
            rec.check_count = len(rec.check_ids)
            rec.check_done_count = len(done)
            rec.check_overdue_count = len(pending.filtered(
                lambda c: c.due_date and c.due_date < today
            ))
            rec.check_finding_count = len(done.filtered(lambda c: c.outcome == 'finding'))
            due_dates = pending.mapped('due_date')
            rec.next_check_date = min(due_dates) if due_dates else False

    @api.depends(
        'capa_type', 'status', 'check_done_count', 'check_finding_count',
        'check_ids.deviation_id', 'check_ids.superseded', 'planned_check_count', 'restarted_on',
    )
    def _compute_effectiveness_check(self):
        preventive = self.filtered(lambda c: c.capa_type == 'preventive')
        res = super(TextileCapa, self - preventive)._compute_effectiveness_check()
        for rec in preventive:
            checks = rec._active_checks()
            deviations = checks.mapped('deviation_id')
            if rec.planned_check_count:
                cycles = self.env._(
                    '%(done)s of %(planned)s',
                    done=rec.check_done_count,
                    planned=rec.planned_check_count,
                )
            else:
                cycles = str(rec.check_done_count)
            lines = [
                self.env._('Cycles completed: %s', cycles),
                self.env._('Findings raised: %s', rec.check_finding_count),
                self.env._(
                    'Deviations opened: %s',
                    '%s (%s)' % (len(deviations), ', '.join(deviations.mapped('name')))
                    if deviations else '0',
                ),
            ]
            superseded = rec.check_ids.filtered('superseded')
            if superseded:
                lines.append(self.env._(
                    'Cycle restarted on %(date)s; %(count)s earlier check(s) superseded and not counted.',
                    date=format_datetime(self.env, rec.restarted_on),
                    count=len(superseded),
                ))
            rec.effectiveness_check = '\n'.join(lines)
        return res

    @api.depends(
        'capa_type', 'status', 'trigger_type', 'control_nature',
        'cycle_count', 'backstop_date', 'restarted_on', 'check_ids',
        'check_ids.state', 'check_ids.due_date', 'check_ids.superseded',
    )
    def _compute_schedule_state(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.backstop_reached = bool(rec.backstop_date and rec.backstop_date <= today)
            if rec.capa_type != 'preventive':
                rec.planned_check_count = 0
                rec.schedule_complete = True
                rec.effectiveness_ready = True
                rec.effectiveness_block_reason = ''
                continue
            if rec.control_nature == 'campaign':
                rec.planned_check_count = rec.cycle_count
            else:
                rec.planned_check_count = 0

            active = rec._active_checks()
            done = rec.check_done_count
            if rec.control_nature == 'campaign' and rec.planned_check_count:
                rec.schedule_complete = done >= rec.planned_check_count or rec.backstop_reached
            else:
                rec.schedule_complete = done >= 1 or rec.backstop_reached

            reason = ''
            if not rec.schedule_complete:
                if rec.trigger_type == 'batch' and not active:
                    reason = self.env._(
                        'Waiting for the first quality check on material in scope to complete%(since)s. '
                        'A surveillance check is raised each time a matching incoming, manufacturing, or '
                        'delivery quality check completes — pass or fail. If none complete, the schedule '
                        'completes on the backstop date (%(backstop)s).',
                        since=(self.env._(' since the cycle was restarted') if rec.restarted_on else ''),
                        backstop=rec.backstop_date or self.env._('set on start'),
                    )
                elif not active:
                    reason = self.env._('No check has been scheduled yet.')
                elif done == 0:
                    reason = self.env._(
                        'No cycle of the check has completed yet. The first is due %s.',
                        rec.next_check_date or self.env._('once a quality check completes'),
                    )
                else:
                    reason = self.env._(
                        '%(done)s of %(planned)s planned checks completed.',
                        done=done,
                        planned=rec.planned_check_count,
                    )
            elif rec.check_overdue_count:
                reason = self.env._(
                    '%s check(s) are overdue and must be closed out first.',
                    rec.check_overdue_count,
                )
            rec.effectiveness_ready = bool(rec.schedule_complete and not rec.check_overdue_count)
            rec.effectiveness_block_reason = reason

    def _validate_preventive_setup(self):
        for rec in self:
            missing = []
            if not rec.trigger_type:
                missing.append(self.env._('Check Trigger'))
            if not rec.control_nature:
                missing.append(self.env._('Control Nature'))
            if rec.trigger_type == 'time' and not (rec.interval_count and rec.interval_uom):
                missing.append(self.env._('Check interval'))
            if rec.control_nature == 'campaign' and rec.cycle_count < 1:
                missing.append(
                    self.env._('Checks to Observe')
                    if rec.trigger_type == 'batch'
                    else self.env._('Number of Checks')
                )
            if missing:
                raise UserError(self.env._(
                    'Before starting preventive CAPA %(capa)s, state: %(missing)s.',
                    capa=rec.name,
                    missing=', '.join(missing),
                ))

    def _next_due_date(self):
        self.ensure_one()
        key = _INTERVAL_KEYS.get(self.interval_uom, 'months')
        delta = relativedelta(**{key: max(self.interval_count, 1)})
        last = max(self._active_checks().mapped('due_date') or [False]) or fields.Date.context_today(self)
        return last + delta

    def _create_check(self, due_date, production=None, picking=None, trigger_check=None):
        self.ensure_one()
        return self.env['textile.capa.check'].sudo().create({
            'capa_id': self.id,
            'occurrence_no': len(self.check_ids) + 1,
            'owner_id': self.assigned_to.id,
            'due_date': due_date,
            'production_id': production.id if production else False,
            'picking_id': picking.id if picking else False,
            'trigger_check_id': trigger_check.id if trigger_check else False,
        })

    def _generate_due_time_checks(self):
        for rec in self:
            if rec.status != 'in_progress' or rec.trigger_type != 'time':
                continue
            active = rec._active_checks()
            if active.filtered(lambda c: c.state == 'pending'):
                continue
            if rec.control_nature == 'campaign' and rec.planned_check_count and len(active) >= rec.planned_check_count:
                continue
            if rec.backstop_reached:
                continue
            rec._create_check(rec._next_due_date())

    def _surveillance_scope_match(self, subject):
        """Return True when the checked subject falls inside this preventive CAPA's scope."""
        self.ensure_one()
        company = subject['company']
        if self.company_id and company and self.company_id != company:
            return False
        if self.scope_product_ids and not (self.scope_product_ids & subject['products']):
            return False
        if self.scope_workcenter_ids and not (self.scope_workcenter_ids & subject['workcenters']):
            return False
        if self.scope_location_ids and not any(
            loc.parent_path.startswith(scope_loc.parent_path)
            for loc in subject['locations']
            for scope_loc in self.scope_location_ids
        ):
            return False
        return True

    @api.model
    def _capas_watching_check(self, qc_check):
        """Find started check-triggered preventive CAPAs watching ``qc_check``."""
        subject = qc_check._textile_surveillance_subject()
        candidates = self.sudo().search([
            ('capa_type', '=', 'preventive'),
            ('status', '=', 'in_progress'),
            ('trigger_type', '=', 'batch'),
        ])
        watching_ids = []
        for capa in candidates:
            if capa.backstop_reached:
                continue
            active = capa._active_checks()
            if capa.cycle_count and len(active) >= capa.cycle_count:
                continue
            if qc_check in active.mapped('trigger_check_id'):
                continue
            if capa._surveillance_scope_match(subject):
                watching_ids.append(capa.id)
        return self.sudo().browse(watching_ids)

    @api.model
    def _observe_check(self, qc_checks):
        """Create a preventive surveillance check for each completed quality check in scope."""
        today = fields.Date.context_today(self)
        for qc_check in qc_checks:
            subject = qc_check._textile_surveillance_subject()
            production = subject['production']
            picking = subject['picking']
            label = qc_check._textile_surveillance_label()
            for capa in self._capas_watching_check(qc_check):
                check = capa._create_check(
                    today + relativedelta(days=_CHECK_REVIEW_DAYS),
                    production=production,
                    picking=picking,
                    trigger_check=qc_check,
                )
                check.message_post(body=self.env._('Raised on completion of %s.', label))
                capa.message_post(body=self.env._(
                    '%(test)s completed in scope — surveillance check %(check)s raised.',
                    test=label,
                    check=check.name,
                ))
                origin = production or picking
                if origin:
                    origin.message_post(body=self.env._(
                        'Placed under preventive surveillance by CAPA %s. '
                        'This is a surveillance check, not a deviation, and does not block release.',
                        capa.name,
                    ))

    @api.model
    def _cron_textile_preventive_checks(self):
        """Advance time-triggered preventive schedules, log backstops, and schedule reviews."""
        today = fields.Date.context_today(self)
        running = self.sudo().search([
            ('capa_type', '=', 'preventive'),
            ('status', '=', 'in_progress'),
        ])
        running._generate_due_time_checks()
        for capa in running.filtered(lambda c: c.backstop_date and c.backstop_date <= today):
            capa.message_post(body=self.env._(
                'Backstop date %s reached. The schedule is treated as complete '
                'and effectiveness may now be assessed on the evidence gathered.',
                capa.backstop_date,
            ))
        due_review = self.sudo().search([
            ('capa_type', '=', 'preventive'),
            ('control_nature', '=', 'permanent'),
            ('review_date', '<=', today),
        ])
        for capa in due_review:
            owner = capa.handover_owner_id or capa.assigned_to
            capa.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=owner.id,
                summary=self.env._('Review permanent control from CAPA %s', capa.name),
                note=self.env._('Decide whether this preventive control remains warranted.'),
            )
            months = max(capa.review_interval_months, 1)
            capa.review_date = today + relativedelta(months=months)

    def action_view_checks(self):
        self.ensure_one()
        return {
            'name': self.env._('Recurring Checks'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'textile.capa.check',
            'domain': [('capa_id', '=', self.id)],
            'context': {'default_capa_id': self.id},
        }

    def _textile_check_can_start(self):
        res = super()._textile_check_can_start()
        if self.preventive_managed:
            self._validate_preventive_setup()
        return res

    def _textile_after_start(self):
        super()._textile_after_start()
        if not self.preventive_managed:
            return
        today = fields.Date.context_today(self)
        if self.trigger_type == 'batch' and not self.backstop_date:
            self.backstop_date = today + relativedelta(months=_DEFAULT_BACKSTOP_MONTHS)
        if self.control_nature == 'permanent' and not self.review_date:
            self.review_date = today + relativedelta(months=max(self.review_interval_months, 1))
        if self.trigger_type == 'time':
            self._create_check(self._next_due_date())
        self.message_post(body=self.env._(
            'Preventive action started. Scope: %(scope)s. Schedule: %(schedule)s.',
            scope=self.scope_summary,
            schedule=self._schedule_summary(),
        ))
        if self.trigger_type == 'batch':
            self.message_post(body=self.env._(
                'No check is created immediately. A check is raised each time a matching quality '
                'check completes in scope (pass or fail).'
            ))

    def _textile_check_can_verify(self):
        res = super()._textile_check_can_verify()
        if self.preventive_managed and not self.effectiveness_ready:
            raise UserError(self.env._(
                'Effectiveness of preventive CAPA %(capa)s cannot be declared yet. %(reason)s',
                capa=self.name,
                reason=self.effectiveness_block_reason,
            ))
        return res

    def _textile_check_can_close(self):
        super()._textile_check_can_close()
        if not self.preventive_managed:
            return
        if not self.effectiveness_ready:
            raise UserError(self.env._(
                'Preventive CAPA %(capa)s cannot close yet. %(reason)s',
                capa=self.name,
                reason=self.effectiveness_block_reason,
            ))
        if self.control_nature == 'permanent' and not (self.handover_owner_id and self.review_date):
            raise UserError(self.env._(
                'CAPA %s established a permanent control. Name the Control Owner After Closure '
                'and Next Review Date before closing.',
                self.name,
            ))

    def _textile_after_close(self):
        super()._textile_after_close()
        if not self.preventive_managed:
            return
        pending = self.check_ids.filtered(lambda c: c.state == 'pending')
        if self.control_nature == 'permanent':
            self.message_post(body=self.env._(
                'The permanent control established by this CAPA continues under %(owner)s '
                'and is next reviewed on %(date)s.',
                owner=self.handover_owner_id.display_name,
                date=self.review_date,
            ))
            if pending:
                pending.sudo().write({'owner_id': self.handover_owner_id.id})
        else:
            pending.sudo().write({
                'state': 'not_applicable',
                'finding': self.env._('Campaign closed with the CAPA.'),
            })

    def action_restart_cycle(self, reason=None):
        """Restart the preventive surveillance cycle, superseding earlier checks."""
        self._check_qc_manager(self.env._('Only a Quality Manager can restart a preventive cycle.'))
        for rec in self:
            if not rec.preventive_managed or rec.status != 'in_progress':
                raise UserError(self.env._(
                    'Only an In Progress preventive CAPA can have its cycle restarted.'
                ))
        reason = (reason or '').strip()
        if not reason:
            self.ensure_one()
            return {
                'name': self.env._('Restart Cycle'),
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': 'textile.capa.restart.wizard',
                'target': 'new',
                'context': {'default_capa_id': self.id},
            }
        today = fields.Date.context_today(self)
        for rec in self:
            restarted_on = self.env.cr.now()
            previous = rec.check_ids.filtered(lambda c: not c.superseded)
            previous.filtered(lambda c: c.state == 'pending').sudo().write({
                'state': 'not_applicable',
                'finding': self.env._('Superseded — cycle restarted: %s', reason),
            })
            previous.sudo().write({
                'superseded': True,
                'superseded_on': restarted_on,
            })
            vals = {'restarted_on': restarted_on}
            if rec.trigger_type == 'batch':
                vals['backstop_date'] = today + relativedelta(months=_DEFAULT_BACKSTOP_MONTHS)
            rec.write(vals)
            if rec.trigger_type == 'time':
                rec._create_check(rec._next_due_date())
            rec.message_post(body=self.env._(
                'Surveillance cycle restarted by %(user)s.\nReason: %(reason)s\n'
                '%(count)s earlier check(s) marked superseded. Schedule: %(schedule)s.',
                user=self.env.user.display_name,
                reason=reason,
                count=len(previous),
                schedule=rec._schedule_summary(),
            ))
        return True

