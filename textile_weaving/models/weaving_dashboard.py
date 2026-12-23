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
from datetime import timedelta

from odoo import api, fields, models


class TextileProductionPlanningDashboard(models.Model):
    _inherit = 'textile.production.planning'

    @api.model
    def _get_dashboard_date_start(self, period):
        today = fields.Date.context_today(self)
        if period == 'today':
            return today
        if period == 'week':
            return today - timedelta(days=today.weekday())
        if period == 'month':
            return today.replace(day=1)
        return False

    @api.model
    def get_weaving_dashboard_data(self, period='month'):
        company_ids = self.env.companies.ids
        date_start = self._get_dashboard_date_start(period)

        plan_domain = [('company_id', 'in', company_ids)]
        if date_start:
            plan_domain.append(('planning_date', '>=', date_start))
        plans = self.search(plan_domain)

        mo_domain = [
            ('company_id', 'in', company_ids),
            '|',
            ('is_weaving_order', '=', True),
            ('production_planning_id', '!=', False),
        ]
        if date_start:
            mo_domain.append(('date_start', '>=', fields.Datetime.to_datetime(date_start)))
        mos = self.env['mrp.production'].search(mo_domain)

        workorders = self.env['mrp.workorder'].search([
            ('company_id', 'in', company_ids),
            '|',
            ('production_id.is_weaving_order', '=', True),
            ('production_id.production_planning_id', '!=', False),
            ('state', 'in', ('ready', 'progress')),
        ])

        shift_domain = [('company_id', 'in', company_ids)]
        if date_start:
            shift_domain.append(('date', '>=', date_start))
        shifts = self.env['textile.weaving.shift.entry'].search(shift_domain)
        confirmed_shifts = shifts.filtered(lambda s: s.state == 'confirmed')

        shift_labels = dict(
            self.env['textile.weaving.shift.entry']._fields['shift'].selection
        )
        by_shift = []
        max_shift_produced = 0.0
        for key, label in shift_labels.items():
            subset = confirmed_shifts.filtered(lambda s: s.shift == key)
            produced = round(sum(subset.mapped('produced_qty')), 2)
            max_shift_produced = max(max_shift_produced, produced)
            by_shift.append({
                'key': key,
                'label': label,
                'produced': produced,
                'waste': round(sum(subset.mapped('waste_qty')), 2),
                'downtime': round(sum(subset.mapped('downtime_minutes')), 1),
                'count': len(subset),
                'pct': 0,
            })
        if max_shift_produced > 0:
            for item in by_shift:
                item['pct'] = int(round((item['produced'] / max_shift_produced) * 100))

        # Collect work centers referenced by weaving plans/workorders/shifts
        wc_ids = set(workorders.mapped('workcenter_id').ids)
        wc_ids.update(confirmed_shifts.mapped('workcenter_id').ids)
        wc_ids.update(
            self.env['textile.production.planning.operation']
            .search([('planning_id.company_id', 'in', company_ids)])
            .mapped('workcenter_id')
            .ids
        )
        workcenters = self.env['mrp.workcenter'].browse(list(wc_ids)).exists().sorted('name')
        looms = []
        for wc in workcenters:
            wc_shifts = confirmed_shifts.filtered(lambda s: s.workcenter_id == wc)
            wc_wos = workorders.filtered(lambda w: w.workcenter_id == wc)
            looms.append({
                'id': wc.id,
                'name': wc.name,
                'working_state': getattr(wc, 'working_state', 'normal'),
                'max_capacity': wc.max_capacity,
                'active_wos': len(wc_wos),
                'produced_qty': round(sum(wc_shifts.mapped('produced_qty')), 2),
                'waste_qty': round(sum(wc_shifts.mapped('waste_qty')), 2),
                'downtime_minutes': round(sum(wc_shifts.mapped('downtime_minutes')), 1),
            })

        req_enabled = self.env['textile.material.requisition']._is_material_requisition_enabled()
        requisitions_data = {'submitted': 0, 'approved': 0, 'issued': 0, 'total': 0}
        if req_enabled:
            reqs = self.env['textile.material.requisition'].search([
                ('company_id', 'in', company_ids),
            ])
            requisitions_data = {
                'submitted': len(reqs.filtered(lambda r: r.state == 'submitted')),
                'approved': len(reqs.filtered(lambda r: r.state == 'approved')),
                'issued': len(reqs.filtered(lambda r: r.state == 'issued')),
                'total': len(reqs),
            }

        # Daily production trend (confirmed shift entries grouped by date)
        trend_map = {}
        for s in confirmed_shifts:
            if not s.date:
                continue
            key = str(s.date)
            bucket = trend_map.setdefault(key, {'date': key, 'produced': 0.0, 'waste': 0.0})
            bucket['produced'] += s.produced_qty
            bucket['waste'] += s.waste_qty
        daily_trend = [
            {
                'date': row['date'],
                'produced': round(row['produced'], 2),
                'waste': round(row['waste'], 2),
            }
            for row in sorted(trend_map.values(), key=lambda r: r['date'])[-14:]
        ]

        # Active MOs: Planned vs Actual Shift Produced
        active_mo_recs = mos.filtered(lambda m: m.state in ('confirmed', 'progress', 'to_close'))[:6]
        active_mos = []
        for mo in active_mo_recs:
            target = mo.product_qty or 0.0
            actual = mo.total_shift_produced_qty or 0.0
            pct = min(100, int(round((actual / target) * 100))) if target > 0 else 0
            active_mos.append({
                'id': mo.id,
                'name': mo.name,
                'fabric': mo.product_id.display_name or '-',
                'product_qty': round(target, 2),
                'shift_produced': round(actual, 2),
                'uom': mo.product_uom_id.name or '',
                'pct': pct,
            })

        return {
            'period': period,
            'planning': {
                'draft': len(plans.filtered(lambda p: p.state == 'draft')),
                'waiting_material': len(plans.filtered(lambda p: p.state == 'waiting_material')),
                'confirmed': len(plans.filtered(lambda p: p.state == 'confirmed')),
                'done': len(plans.filtered(lambda p: p.state == 'done')),
                'total': len(plans),
                'total_planned_length': round(
                    sum(plans.filtered(lambda p: p.state != 'cancelled').mapped('planned_length')), 2
                ),
            },
            'manufacturing': {
                'confirmed': len(mos.filtered(lambda m: m.state == 'confirmed')),
                'progress': len(mos.filtered(lambda m: m.state == 'progress')),
                'to_close': len(mos.filtered(lambda m: m.state == 'to_close')),
                'done': len(mos.filtered(lambda m: m.state == 'done')),
                'total': len(mos),
                'workorder_ready': len(workorders.filtered(lambda w: w.state == 'ready')),
                'workorder_progress': len(workorders.filtered(lambda w: w.state == 'progress')),
            },
            'shift': {
                'total_produced': round(sum(confirmed_shifts.mapped('produced_qty')), 2),
                'total_waste': round(sum(confirmed_shifts.mapped('waste_qty')), 2),
                'total_downtime': round(sum(confirmed_shifts.mapped('downtime_minutes')), 1),
                'entry_count': len(confirmed_shifts),
                'by_shift': by_shift,
            },
            'looms': looms,
            'requisition_enabled': req_enabled,
            'requisitions': requisitions_data,
            'daily_trend': daily_trend,
            'active_mos': active_mos,
        }
