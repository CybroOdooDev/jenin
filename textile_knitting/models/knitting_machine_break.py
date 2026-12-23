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


class KnittingMachineBreak(models.Model):
    _name = 'knitting.machine.break'
    _description = 'Knitting Machine Break / Stoppage'
    _order = 'start_time desc, id desc'

    production_id = fields.Many2one(
        'mrp.production',
        string='Knitting Order',
        required=True,
        ondelete='cascade',
        domain="[('production_type', '=', 'knitting'), ('state', 'not in', ('done', 'cancel'))]",
    )
    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        related='production_id.knitting_program_id',
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='production_id.company_id',
        store=True,
        readonly=True,
    )
    machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        domain="[('is_knitting_machine', '=', True)]",
        required=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
    )
    start_time = fields.Datetime(
        default=fields.Datetime.now,
        required=True,
    )
    end_time = fields.Datetime()
    duration_minutes = fields.Float(
        string='Duration (Min)',
        compute='_compute_duration_minutes',
        store=True,
    )
    reason_id = fields.Many2one(
        'knitting.break.reason',
        string='Break Reason',
        required=True,
    )
    remarks = fields.Char()

    @api.depends('production_id.name', 'machine_id.name', 'reason_id.name')
    def _compute_display_name(self):
        for rec in self:
            parts = [p for p in (rec.production_id.name, rec.machine_id.name, rec.reason_id.name) if p]
            rec.display_name = ' - '.join(parts) if parts else self.env._('New Machine Break')

    @api.depends('start_time', 'end_time')
    def _compute_duration_minutes(self):
        for rec in self:
            if rec.start_time and rec.end_time and rec.end_time > rec.start_time:
                rec.duration_minutes = (rec.end_time - rec.start_time).total_seconds() / 60.0
            else:
                rec.duration_minutes = 0.0

    @api.onchange('production_id')
    def _onchange_production_id(self):
        if self.production_id:
            if not self.machine_id and self.production_id.knitting_machine_id:
                self.machine_id = self.production_id.knitting_machine_id
            if not self.operator_id and self.production_id.operator_id:
                self.operator_id = self.production_id.operator_id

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

    def write(self, vals):
        for rec in self:
            if rec.production_id and rec.production_id.state in ('done', 'cancel'):
                raise ValidationError(self.env._(
                    'Cannot modify a machine break for a completed or cancelled Knitting Order.'
                ))
        return super().write(vals)

    @api.constrains('production_id')
    def _check_production_state(self):
        for rec in self:
            if rec.production_id and rec.production_id.state in ('done', 'cancel'):
                raise ValidationError(self.env._(
                    'Cannot record a machine break for a completed or cancelled Knitting Order.'
                ))

    @api.constrains('start_time', 'end_time')
    def _check_times(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.start_time and rec.start_time > now:
                raise ValidationError(self.env._('Break Start Time cannot be in the future.'))
            if rec.end_time and rec.end_time > now:
                raise ValidationError(self.env._('Break End Time cannot be in the future.'))
            if rec.start_time and rec.end_time and rec.end_time <= rec.start_time:
                raise ValidationError(self.env._('Break End Time must be later than Start Time.'))
