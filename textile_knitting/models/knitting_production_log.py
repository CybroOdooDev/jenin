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
from odoo.exceptions import ValidationError


class KnittingProductionLog(models.Model):
    _name = 'knitting.production.log'
    _description = 'Knitting Production Log'
    _order = 'start_time desc, id desc'

    production_id = fields.Many2one(
        'mrp.production',
        string='Knitting Order',
        required=True,
        ondelete='cascade',
        domain="[('production_type', '=', 'knitting')]",
    )
    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        related='production_id.knitting_program_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Greige Fabric',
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
    start_time = fields.Datetime()
    end_time = fields.Datetime()
    last_resume_time = fields.Datetime(copy=False)
    accumulated_seconds = fields.Float(default=0.0, copy=False)
    duration_hours = fields.Float(
        string='Duration (Hours)',
        compute='_compute_duration_hours',
        store=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'To Do'),
            ('running', 'In Progress'),
            ('paused', 'Paused'),
            ('done', 'Done'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
    )
    machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        domain="[('is_knitting_machine', '=', True)]",
        required=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        required=True,
    )
    rpm = fields.Float(string='Machine RPM', default=0.0)
    produced_qty = fields.Float(default=0.0)
    waste_qty = fields.Float(default=0.0)
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit',
        related='production_id.product_uom_id',
        readonly=True,
    )
    notes = fields.Text()

    @api.depends('production_id.name', 'machine_id.name', 'operator_id.name')
    def _compute_display_name(self):
        for rec in self:
            parts = [p for p in (rec.production_id.name, rec.machine_id.name, rec.operator_id.name) if p]
            rec.display_name = ' - '.join(parts) if parts else self.env._('New Production Log')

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
            if rec.state in ('running', 'done'):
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
            if rec.state == 'done':
                continue
            elapsed = 0.0
            if rec.state == 'running' and rec.last_resume_time and now > rec.last_resume_time:
                elapsed = (now - rec.last_resume_time).total_seconds()
            vals = {
                'state': 'done',
                'accumulated_seconds': rec.accumulated_seconds + elapsed,
                'last_resume_time': False,
                'end_time': now,
            }
            if not rec.start_time:
                vals['start_time'] = now
            rec.write(vals)
            if rec.waste_qty > 0 and 'textile.waste' in self.env and rec.product_id:
                self.env['textile.waste']._create_from_source(
                    'knitting.production.log',
                    rec.id,
                    {
                        'company_id': rec.company_id.id,
                        'date': (rec.end_time or now).date(),
                        'stage': 'knitting',
                        'production_id': rec.production_id.id,
                        'workcenter_id': rec.machine_id.id,
                        'operator_id': rec.operator_id.id,
                        'product_id': rec.product_id.id,
                        'source_product_id': rec.product_id.id,
                        'quantity': rec.waste_qty,
                        'source_ref': rec.production_id.name,
                        'notes': rec.notes,
                    },
                )

    @api.onchange('production_id')
    def _onchange_production_id(self):
        if self.production_id:
            if not self.machine_id and self.production_id.knitting_machine_id:
                self.machine_id = self.production_id.knitting_machine_id
            if not self.operator_id and self.production_id.operator_id:
                self.operator_id = self.production_id.operator_id
            if not self.rpm and self.production_id.rpm:
                self.rpm = self.production_id.rpm

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('production_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                if not vals.get('machine_id') and mo.knitting_machine_id:
                    vals['machine_id'] = mo.knitting_machine_id.id
                if not vals.get('operator_id') and mo.operator_id:
                    vals['operator_id'] = mo.operator_id.id
        return super().create(vals_list)

    @api.constrains('rpm', 'produced_qty', 'waste_qty', 'state')
    def _check_non_negative_values(self):
        for rec in self:
            if rec.rpm < 0:
                raise ValidationError(self.env._('Machine RPM cannot be negative.'))
            if rec.produced_qty < 0 or rec.waste_qty < 0:
                raise ValidationError(self.env._('Produced quantity and waste quantity cannot be negative.'))
            if rec.state == 'done' and rec.produced_qty == 0 and rec.waste_qty == 0:
                raise ValidationError(self.env._(
                    'Enter either a Produced Qty or Waste Qty greater than zero before stopping.'
                ))

    @api.constrains('start_time', 'end_time')
    def _check_shift_times(self):
        for rec in self:
            if rec.start_time and rec.end_time and rec.end_time <= rec.start_time:
                raise ValidationError(self.env._('End Time must be after Start Time.'))
