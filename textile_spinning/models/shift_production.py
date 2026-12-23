# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class TextileSpinningShiftEntry(models.Model):
    _name = 'textile.spinning.shift.entry'
    _description = 'Spinning Shift Production Entry'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )

    date = fields.Date(default=fields.Date.context_today,
        required=True,
    )

    shift = fields.Selection([
        ('shift_a', 'Shift A (Morning)'),
        ('shift_b', 'Shift B (Evening)'),
        ('shift_c', 'Shift C (Night)'),
    ], default='shift_a', required=True)

    production_id = fields.Many2one(
        'mrp.production',
        string='Spinning Order',
        required=True,
        ondelete='cascade',
        domain="['|', ('is_spinning_order', '=', True), ('spinning_plan_id', '!=', False)]",
    )

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Planning',
        related='production_id.spinning_plan_id',
        store=True,
        readonly=True,
    )

    workorder_id = fields.Many2one(
        'mrp.workorder',
        string='Work Order',
        domain="[('production_id', '=', production_id)]",
    )

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Machine / Work Center',
        required=True,
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Yarn',
        related='production_id.product_id',
        store=True,
        readonly=True,
    )

    company_id = fields.Many2one(
        'res.company',
        related='production_id.company_id',
        store=True,
        readonly=True,
    )

    operator_id = fields.Many2one(
        'hr.employee',
    )

    produced_qty = fields.Float(
        default=0.0,
    )

    waste_qty = fields.Float(
        default=0.0,
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='production_id.product_uom_id',
        readonly=True,
    )

    downtime_minutes = fields.Float(
        string='Downtime (min)',
        default=0.0,
    )

    start_time = fields.Datetime()
    end_time = fields.Datetime()
    last_resume_time = fields.Datetime(copy=False)
    accumulated_seconds = fields.Float(default=0.0, copy=False)
    duration_hours = fields.Float(
        string='Duration (Hours)',
        compute='_compute_duration_hours',
        store=True,
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'In Progress'),
        ('paused', 'Paused'),
        ('confirmed', 'Confirmed'),
    ], string='Status', default='draft')

    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.spinning.shift.entry'
                ) or 'New'
            if vals.get('production_id') and not vals.get('workcenter_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                wo = self._get_default_workorder(mo)
                if wo:
                    vals.setdefault('workorder_id', wo.id)
                    if wo.workcenter_id:
                        vals['workcenter_id'] = wo.workcenter_id.id
        return super().create(vals_list)

    @staticmethod
    def _get_default_workorder(production):
        if not production or not production.workorder_ids:
            return production.workorder_ids[:0]
        ring_wo = production.workorder_ids.filtered(
            lambda w: 'ring' in (w.name or '').lower() or 'spin' in (w.name or '').lower()
        )
        return (ring_wo or production.workorder_ids)[-1:]

    @api.onchange('production_id')
    def _onchange_production_id(self):
        if not self.production_id:
            self.workorder_id = False
            return
        wo = self._get_default_workorder(self.production_id)
        if wo:
            self.workorder_id = wo
            if wo.workcenter_id:
                self.workcenter_id = wo.workcenter_id

    @api.onchange('workorder_id')
    def _onchange_workorder_id(self):
        if self.workorder_id and self.workorder_id.workcenter_id:
            self.workcenter_id = self.workorder_id.workcenter_id

    @api.constrains('produced_qty', 'waste_qty', 'downtime_minutes')
    def _check_non_negative(self):
        for rec in self:
            if (
                rec.produced_qty < 0
                or rec.waste_qty < 0
                or rec.downtime_minutes < 0
            ):
                raise ValidationError(self.env._(
                    'Produced Qty, Waste Qty, and Downtime cannot be negative.'
                ))

    @api.depends('start_time', 'end_time', 'accumulated_seconds', 'state')
    def _compute_duration_hours(self):
        for rec in self:
            if rec.accumulated_seconds > 0:
                rec.duration_hours = rec.accumulated_seconds / 3600.0
            elif rec.start_time and rec.end_time and rec.end_time > rec.start_time:
                rec.duration_hours = (rec.end_time - rec.start_time).total_seconds() / 3600.0
            else:
                rec.duration_hours = 0.0

    def action_start(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.state in ('running', 'confirmed'):
                continue
            vals = {
                'state': 'running',
                'last_resume_time': now,
                'end_time': False,
            }
            if not rec.start_time:
                vals['start_time'] = now
            rec.write(vals)

    def action_pause(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.state != 'running':
                continue
            elapsed = 0.0
            if rec.last_resume_time and now > rec.last_resume_time:
                elapsed = (now - rec.last_resume_time).total_seconds()
            rec.write({
                'state': 'paused',
                'accumulated_seconds': rec.accumulated_seconds + elapsed,
                'last_resume_time': False,
                'end_time': now,
            })

    def action_stop(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.state == 'confirmed':
                continue
            elapsed = 0.0
            if rec.state == 'running' and rec.last_resume_time and now > rec.last_resume_time:
                elapsed = (now - rec.last_resume_time).total_seconds()
            vals = {
                'state': 'confirmed',
                'accumulated_seconds': rec.accumulated_seconds + elapsed,
                'last_resume_time': False,
                'end_time': now,
            }
            if not rec.start_time:
                vals['start_time'] = now
            rec.write(vals)

    def action_confirm(self):
        for rec in self:
            if rec.produced_qty <= 0 and rec.waste_qty <= 0:
                raise UserError(self.env._('Please enter Produced Qty or Waste Qty before confirming.'))
            rec.state = 'confirmed'
            if rec.waste_qty > 0 and 'textile.waste' in self.env and rec.yarn_id:
                self.env['textile.waste']._create_from_source(
                    'textile.spinning.shift.entry',
                    rec.id,
                    {
                        'company_id': rec.company_id.id,
                        'date': rec.date,
                        'stage': 'spinning',
                        'production_id': rec.production_id.id,
                        'workcenter_id': rec.workcenter_id.id,
                        'operator_id': rec.operator_id.id,
                        'product_id': rec.yarn_id.id,
                        'source_product_id': rec.yarn_id.id,
                        'quantity': rec.waste_qty,
                        'source_ref': rec.name,
                        'notes': rec.notes,
                    },
                )

    def action_reset_to_draft(self):
        self.write({'state': 'draft'})
