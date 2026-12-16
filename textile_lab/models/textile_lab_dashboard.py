# -*- coding: utf-8 -*-
"""Figures for the Lab dashboard."""
from datetime import timedelta

from odoo import api, fields, models

DIP_CLOSED_STATES = ('approved', 'rejected', 'cancelled')
ORDER_ACTIVE_STATES = ('confirmed', 'progress', 'to_close')
# Lab dip states grouped into the stages shown on the dashboard.
DIP_STAGES = [
    ('new', ('draft', 'standard_check')),
    ('recipe', ('recipe_creation', 'recipe_approved')),
    ('sampling', ('in_progress', 'submitted')),
    ('buyer', ('sent',)),
]


class TextileLabDashboard(models.AbstractModel):
    _name = 'textile.lab.dashboard'
    _description = 'Lab Dashboard'

    @api.model
    def _date_start(self, period):
        today = fields.Date.context_today(self)
        if period == 'today':
            return today
        if period == 'week':
            return today - timedelta(days=today.weekday())
        if period == 'month':
            return today.replace(day=1)
        return False

    @api.model
    def get_dashboard_data(self, period='month'):
        """Open work is counted as it stands today; approved, dyed and QC figures follow the period.

        Everything is read with the rights of the current user.
        """
        date_start = self._date_start(period)
        return {
            **self._dip_data(date_start),
            **self._recipe_data(),
            **self._order_data(date_start),
        }

    def _dip_data(self, date_start):
        Dip = self.env['textile.lab.dip']
        company_domain = [('company_id', 'in', self.env.companies.ids)] if 'company_id' in Dip._fields else []
        today = fields.Date.context_today(self)
        open_domain = company_domain + [('state', 'not in', DIP_CLOSED_STATES)]
        overdue_domain = open_domain + [('date_due', '<', today)]
        closed_domain = company_domain + ([('date_requested', '>=', date_start)] if date_start else [])
        approved_domain = closed_domain + [('state', '=', 'approved')]
        rejected_domain = closed_domain + [('state', '=', 'rejected')]

        open_dips = Dip.search(open_domain)
        stages = {key: len(open_dips.filtered(lambda d: d.state in states)) for key, states in DIP_STAGES}
        state_labels = dict(Dip._fields['state']._description_selection(self.env))
        # Dips with a due date first, the oldest on top.
        attention = open_dips.sorted(lambda d: (not d.date_due, d.date_due or today, d.id))[:8]
        return {
            'dips': {
                'open': len(open_dips),
                **stages,
                'overdue': Dip.search_count(overdue_domain),
                'approved': Dip.search_count(approved_domain),
                'rejected': Dip.search_count(rejected_domain),
            },
            'dip_list': [{
                'id': dip.id,
                'name': dip.name,
                'shade': dip.shade_id.name or dip.buyer_reference or '',
                'colour': dip._target_colour() or '',
                'partner': dip.partner_id.name or '',
                'state': state_labels.get(dip.state, dip.state),
                'due': fields.Date.to_string(dip.date_due) if dip.date_due else '',
                'overdue': bool(dip.date_due and dip.date_due < today),
            } for dip in attention],
            'dip_domains': {
                'open': open_domain,
                'overdue': overdue_domain,
                'approved': approved_domain,
            },
        }

    def _recipe_data(self):
        Recipe = self.env['textile.lab.recipe']
        return {
            'recipes': {
                **{state: Recipe.search_count([('state', '=', state)])
                   for state in ('draft', 'approved', 'obsolete')},
            },
        }

    def _order_data(self, date_start):
        Production = self.env['mrp.production']
        empty = {
            'orders': False, 'active_orders': [], 'qc_results': [], 'trend': [], 'top_shades': [],
            'order_domains': {},
        }
        # Users without Manufacturing access still get the lab figures.
        if not Production.has_access('read'):
            return empty

        base = [('company_id', 'in', self.env.companies.ids), ('is_dyeing_order', '=', True)]
        active_domain = base + [('state', 'in', ORDER_ACTIVE_STATES)]
        done_domain = base + [('state', '=', 'done')]
        if date_start:
            done_domain.append(('date_finished', '>=', fields.Datetime.to_string(
                fields.Datetime.to_datetime(date_start))))
        active = Production.search(active_domain, order='date_start, id')
        done = Production.search(done_domain, order='date_finished')

        input_kg = dyed_kg = 0.0
        trend, shades = {}, {}
        for order in done:
            greige_kg = order._dye_weight()
            finished = order.finished_weight or greige_kg
            input_kg += greige_kg
            dyed_kg += finished
            if order.date_finished:
                day = fields.Datetime.context_timestamp(self, order.date_finished).date()
                trend[day] = trend.get(day, 0.0) + finished
            if order.shade_id:
                shades[order.shade_id] = shades.get(order.shade_id, 0.0) + finished

        qc_orders = Production.search(
            base + [('qc_hex', '!=', False), ('state', '!=', 'cancel')], order='id desc', limit=8)
        return {
            'orders': {
                **{state: len(active.filtered(lambda o: o.state == state)) for state in ORDER_ACTIVE_STATES},
                'active': len(active),
                'waiting_qc': len(active.filtered('dye_qc_open')),
                'done': len(done),
                'dyed_kg': round(dyed_kg, 2),
                'loss_percent': round((input_kg - dyed_kg) / input_kg * 100, 2) if input_kg else 0.0,
            },
            'active_orders': [self._order_progress(order) for order in active[:8]],
            'qc_results': [{
                'id': order.id,
                'name': order.name,
                'shade': order.shade_id.name or '',
                'target': order.shade_id.hex_code or '',
                'measured': order.qc_hex,
                'delta_e': round(order.qc_delta_e, 2),
                'ok': order.qc_within_tolerance,
            } for order in qc_orders],
            'trend': [{'date': fields.Date.to_string(day), 'kg': round(kg, 2)}
                      for day, kg in sorted(trend.items())],
            'top_shades': [{'name': shade.name, 'colour': shade.hex_code or '', 'kg': round(kg, 2)}
                           for shade, kg in sorted(shades.items(), key=lambda item: -item[1])[:6]],
            'order_domains': {'active': active_domain, 'done': done_domain},
        }

    def _order_progress(self, order):
        steps = order.workorder_ids.filtered(lambda w: w.state != 'cancel')
        finished = steps.filtered(lambda w: w.state == 'done')
        current = (steps - finished)[:1]
        return {
            'id': order.id,
            'name': order.name,
            'shade': order.shade_id.name or '',
            'colour': order.shade_id.hex_code or '',
            'fabric': order.greige_product_id.display_name or order.product_id.display_name,
            'weight': round(order._dye_weight(), 2),
            'step': current.name or '',
            'steps_done': len(finished),
            'steps': len(steps),
            'pct': round(len(finished) * 100 / len(steps)) if steps else 0,
        }
