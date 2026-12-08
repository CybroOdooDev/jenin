# -*- coding: utf-8 -*-
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RecurringFrequencyWizard(models.TransientModel):
    _name = 'equipment.recurring.frequency.wizard'
    _description = 'Configure Equipment Recurring Frequency'

    equipment_id = fields.Many2one(
        'maintenance.equipment',
        string='Equipment',
        required=True,
    )
    recurring_type_id = fields.Many2one(
        'equipment.recurring.type',
        string='Recurring Name',
    )
    frequency = fields.Selection(
        selection=[
            ('days', 'Daily'),
            ('weeks', 'Weekly'),
            ('months', 'Monthly'),
            ('years', 'Yearly'),
        ],
        string='Frequency',
        default='weeks',
        required=True,
    )
    interval_number = fields.Integer(
        string='Repeat every',
        default=1,
        required=True,
    )
    interval_unit_label = fields.Char(compute='_compute_interval_unit_label')
    sun = fields.Boolean(string='Sun', default=False)
    mon = fields.Boolean(string='Mon', default=False)
    tue = fields.Boolean(string='Tue', default=False)
    wed = fields.Boolean(string='Wed', default=False)
    thu = fields.Boolean(string='Thu', default=False)
    fri = fields.Boolean(string='Fri', default=False)
    sat = fields.Boolean(string='Sat', default=False)

    @api.depends('frequency')
    def _compute_interval_unit_label(self):
        labels = {
            'days': 'day(s)',
            'weeks': 'week(s)',
            'months': 'month(s)',
            'years': 'year(s)',
        }
        for wiz in self:
            wiz.interval_unit_label = labels.get(wiz.frequency, 'week(s)')

    def _compute_initial_next_date(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        if self.frequency == 'weeks':
            mapping = [
                ('mon', 0), ('tue', 1), ('wed', 2), ('thu', 3),
                ('fri', 4), ('sat', 5), ('sun', 6),
            ]
            weekdays = sorted(idx for fname, idx in mapping if self[fname])
            if weekdays:
                cur_wd = today.weekday()
                upcoming = [wd for wd in weekdays if wd >= cur_wd]
                if upcoming:
                    return today + relativedelta(days=(upcoming[0] - cur_wd))
                days_ahead = (7 - cur_wd) + weekdays[0] + 7 * max(0, self.interval_number - 1)
                return today + relativedelta(days=days_ahead)
        return today + relativedelta(**{self.frequency: self.interval_number})

    def action_save(self):
        self.ensure_one()
        if self.interval_number <= 0:
            raise ValidationError(_('Repeat every must be greater than zero.'))

        equipment = self.equipment_id
        rec_type = self.recurring_type_id or equipment.recurring_type_id
        if not rec_type:
            rec_type = self.env['equipment.recurring.type'].search([], limit=1)
        if not rec_type:
            raise ValidationError(_('Please select a Recurring Name before configuring frequency.'))

        next_date = self._compute_initial_next_date()
        vals = {
            'equipment_id': equipment.id,
            'recurring_type_id': rec_type.id,
            'interval_type': self.frequency,
            'interval_number': self.interval_number,
            'next_schedule_date': next_date,
            'sun': self.sun if self.frequency == 'weeks' else False,
            'mon': self.mon if self.frequency == 'weeks' else False,
            'tue': self.tue if self.frequency == 'weeks' else False,
            'wed': self.wed if self.frequency == 'weeks' else False,
            'thu': self.thu if self.frequency == 'weeks' else False,
            'fri': self.fri if self.frequency == 'weeks' else False,
            'sat': self.sat if self.frequency == 'weeks' else False,
            'active': True,
        }
        schedule = equipment.recurring_line_ids[:1]
        if schedule:
            schedule.write(vals)
        else:
            self.env['equipment.recurring.schedule'].create(vals)

        if equipment.recurring_type_id != rec_type:
            equipment.recurring_type_id = rec_type.id
        return {'type': 'ir.actions.act_window_close'}
