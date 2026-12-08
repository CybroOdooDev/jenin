# -*- coding: utf-8 -*-
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    image_1920 = fields.Image(string='Image', max_width=1920, max_height=1920)
    image_128 = fields.Image(
        string='Image 128',
        related='image_1920',
        max_width=128,
        max_height=128,
        store=True,
    )

    # Equipment Details
    asset_no = fields.Char(string='Asset No', copy=False)
    model_no = fields.Char(string='Model No')
    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        check_company=True,
    )

    # Other Details
    owner_type = fields.Selection(
        selection=[
            ('own', 'Own'),
            ('leased', 'Leased'),
            ('customer', 'Customer Owned'),
        ],
        string='Owner Type',
        default='own',
    )
    manufacturer_id = fields.Many2one('res.partner', string='Manufacturer')
    brand = fields.Char(string='Brand')
    purchase_date = fields.Date(string='Purchase Date')
    install_date = fields.Date(string='Install Date')
    equipment_age = fields.Char(
        string='Equipment Age',
        compute='_compute_equipment_age',
    )
    has_warranty = fields.Boolean(string='Warranty')
    is_telemetry = fields.Boolean(string='Telemetry')
    is_energy_star = fields.Boolean(string='Energy Star')

    # Recurring Schedules & Spare Parts
    recurring_type_id = fields.Many2one(
        'equipment.recurring.type',
        string='Recurring Name',
    )
    recurring_line_ids = fields.One2many(
        'equipment.recurring.schedule',
        'equipment_id',
        string='Recurring Schedules',
    )
    recurring_frequency_label = fields.Char(
        string='Recurring Frequency',
        compute='_compute_recurring_summary',
    )
    next_schedule_date = fields.Date(
        string='Next Scheduled Date',
        compute='_compute_recurring_summary',
        inverse='_inverse_next_schedule_date',
    )
    recurring_message = fields.Char(
        string='Recurring Message',
        compute='_compute_recurring_summary',
    )

    # Activity Status Counters for Kanban
    unassigned_activity_count = fields.Integer(
        string='Unassigned',
        compute='_compute_activity_counts',
    )
    open_activity_count = fields.Integer(
        string='Open',
        compute='_compute_activity_counts',
    )
    closed_activity_count = fields.Integer(
        string='Closed',
        compute='_compute_activity_counts',
    )

    @api.depends('purchase_date', 'install_date')
    def _compute_equipment_age(self):
        today = fields.Date.context_today(self)
        for equipment in self:
            start_date = equipment.install_date or equipment.purchase_date
            if not start_date or start_date > today:
                equipment.equipment_age = False
                continue
            delta = relativedelta(today, start_date)
            parts = []
            if delta.years:
                parts.append(f'{delta.years} Year{"s" if delta.years != 1 else ""}')
            if delta.months:
                parts.append(f'{delta.months} Month{"s" if delta.months != 1 else ""}')
            if delta.days or not parts:
                parts.append(f'{delta.days} Day{"s" if delta.days != 1 else ""}')
            equipment.equipment_age = ' '.join(parts)

    @api.depends(
        'recurring_line_ids.interval_type',
        'recurring_line_ids.next_schedule_date',
        'recurring_line_ids.recurring_message',
        'recurring_line_ids.recurring_type_id',
        'recurring_line_ids.active',
    )
    def _compute_recurring_summary(self):
        freq_labels = {
            'days': 'Daily',
            'weeks': 'Weekly',
            'months': 'Monthly',
            'years': 'Yearly',
        }
        for equipment in self:
            schedule = equipment.recurring_line_ids.filtered('active')[:1] or equipment.recurring_line_ids[:1]
            if schedule:
                equipment.recurring_frequency_label = freq_labels.get(schedule.interval_type, '')
                equipment.next_schedule_date = schedule.next_schedule_date
                equipment.recurring_message = schedule.recurring_message
            else:
                equipment.recurring_frequency_label = False
                equipment.next_schedule_date = False
                equipment.recurring_message = False

    def _inverse_next_schedule_date(self):
        for equipment in self:
            schedule = equipment.recurring_line_ids.filtered('active')[:1] or equipment.recurring_line_ids[:1]
            if schedule and equipment.next_schedule_date:
                schedule.next_schedule_date = equipment.next_schedule_date

    @api.onchange('recurring_type_id')
    def _onchange_recurring_type_id(self):
        if self.recurring_type_id and self.recurring_line_ids:
            self.recurring_line_ids[:1].recurring_type_id = self.recurring_type_id

    def action_open_recurring_frequency_wizard(self):
        self.ensure_one()
        schedule = self.recurring_line_ids.filtered('active')[:1] or self.recurring_line_ids[:1]
        ctx = {
            'default_equipment_id': self.id,
            'default_recurring_type_id': self.recurring_type_id.id or (schedule.recurring_type_id.id if schedule else False),
        }
        if schedule:
            ctx.update({
                'default_frequency': schedule.interval_type,
                'default_interval_number': schedule.interval_number,
                'default_sun': schedule.sun,
                'default_mon': schedule.mon,
                'default_tue': schedule.tue,
                'default_wed': schedule.wed,
                'default_thu': schedule.thu,
                'default_fri': schedule.fri,
                'default_sat': schedule.sat,
            })
        else:
            ctx.update({
                'default_frequency': 'weeks',
                'default_interval_number': 1,
                'default_sun': True,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Recurring Frequency',
            'res_model': 'equipment.recurring.frequency.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': ctx,
        }

    def action_delete_recurring(self):
        for equipment in self:
            equipment.recurring_line_ids.unlink()
            equipment.recurring_type_id = False

    @api.depends('maintenance_ids.state', 'maintenance_ids.user_ids')
    def _compute_activity_counts(self):
        for equipment in self:
            requests = equipment.maintenance_ids
            open_requests = requests.filtered(lambda r: r.state not in ('done', 'cancelled'))
            closed_requests = requests.filtered(lambda r: r.state in ('done', 'cancelled'))
            unassigned_requests = open_requests.filtered(lambda r: not r.user_ids)
            equipment.unassigned_activity_count = len(unassigned_requests)
            equipment.open_activity_count = len(open_requests)
            equipment.closed_activity_count = len(closed_requests)

    def action_view_equipment_activities(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Equipment Activities',
            'res_model': 'maintenance.request',
            'view_mode': 'list,kanban,form,calendar',
            'domain': [('equipment_id', '=', self.id)],
            'context': {
                'default_equipment_id': self.id,
                'default_company_id': self.company_id.id,
                'default_maintenance_team_id': self.maintenance_team_id.id,
            },
        }
