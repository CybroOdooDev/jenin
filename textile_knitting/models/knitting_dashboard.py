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
from collections import Counter
from datetime import timedelta

from odoo import api, fields, models


class KnittingDashboard(models.AbstractModel):
    _name = 'knitting.dashboard'
    _description = 'Knitting Operations Dashboard'

    @api.model
    def _get_start_datetime(self, date_range):
        today = fields.Date.context_today(self)
        if date_range == 'today':
            return fields.Datetime.to_string(today)
        if date_range == 'this_week':
            return fields.Datetime.to_string(today - timedelta(days=today.weekday()))
        if date_range == 'this_month':
            return fields.Datetime.to_string(today.replace(day=1))
        return False

    @api.model
    def get_dashboard_data(self, date_range='this_month'):
        company_id = self.env.company.id
        now = fields.Datetime.now()
        start_dt = self._get_start_datetime(date_range)
        since_create = [('create_date', '>=', start_dt)] if start_dt else []

        Mo = self.env['mrp.production']
        Program = self.env['knitting.program']
        Log = self.env['knitting.production.log']
        Break = self.env['knitting.machine.break']
        Req = self.env['knitting.material.requisition']

        base_mo_domain = [
            ('company_id', '=', company_id),
            ('production_type', '=', 'knitting'),
        ] + since_create
        all_mos = Mo.search(base_mo_domain)
        tracked_mos = all_mos.filtered(lambda m: m.state != 'cancel')
        active_mos = tracked_mos.filtered(lambda m: m.state in ('confirmed', 'progress', 'to_close'))
        completed_mos = tracked_mos.filtered(lambda m: m.state == 'done')
        draft_mos = tracked_mos.filtered(lambda m: m.state == 'draft')
        confirmed_mos = tracked_mos.filtered(lambda m: m.state == 'confirmed')
        progress_mos = tracked_mos.filtered(lambda m: m.state in ('progress', 'to_close'))

        late_mos = active_mos.filtered(
            lambda m: (m.date_deadline and m.date_deadline < now)
            or (not m.date_deadline and m.date_finished and m.date_finished < now)
        )

        tracked_count = len(tracked_mos)
        completed_count = len(completed_mos)
        completion_rate = round((completed_count / tracked_count) * 100.0, 1) if tracked_count else 0.0
        completed_qty = round(sum(completed_mos.mapped('qty_produced')), 2)

        # Programmes
        prog_domain = [('company_id', '=', company_id)] + since_create
        all_programs = Program.search(prog_domain)
        tracked_programs = all_programs.filtered(lambda p: p.state != 'cancelled')
        active_programs = tracked_programs.filtered(lambda p: p.state in ('confirmed', 'in_progress'))
        draft_programs = tracked_programs.filtered(lambda p: p.state == 'draft')
        confirmed_programs = tracked_programs.filtered(lambda p: p.state == 'confirmed')
        in_progress_programs = tracked_programs.filtered(lambda p: p.state == 'in_progress')
        done_programs = tracked_programs.filtered(lambda p: p.state == 'done')

        total_planned_qty = round(sum(tracked_programs.mapped('planned_qty')), 2)
        unsplit_qty = round(sum(active_programs.mapped('remaining_qty')), 2)
        allocated_qty = round(max(0.0, total_planned_qty - unsplit_qty), 2)
        allocation_pct = round((allocated_qty / total_planned_qty) * 100.0, 1) if total_planned_qty else 0.0
        weft_count = len(tracked_programs.filtered(lambda p: p.knitting_type == 'weft'))
        warp_count = len(tracked_programs.filtered(lambda p: p.knitting_type == 'warp'))

        # Yarn Requisitions
        req_domain = [
            ('company_id', '=', company_id),
            ('state', 'in', ('submitted', 'approved')),
        ] + since_create
        pending_reqs = Req.search(req_domain)
        shortage_reqs = pending_reqs.filtered(lambda r: r.has_shortage)

        # Charts
        status_chart = {
            'labels': [self.env._('Done'), self.env._('In Progress'), self.env._('Confirmed'), self.env._('Draft')],
            'values': [
                completed_count,
                len(progress_mos),
                len(confirmed_mos),
                len(draft_mos),
            ],
        }

        fabric_stats = {}
        for mo in tracked_mos:
            if not mo.product_id:
                continue
            pid = mo.product_id.id
            if pid not in fabric_stats:
                fabric_stats[pid] = {
                    'name': mo.product_id.display_name,
                    'orders': 0,
                    'qty': 0.0,
                }
            fabric_stats[pid]['orders'] += 1
            fabric_stats[pid]['qty'] += mo.qty_produced or 0.0

        top_fabric_list = sorted(
            fabric_stats.values(),
            key=lambda item: (item['orders'], item['qty']),
            reverse=True,
        )[:5]
        top_fabrics = {
            'labels': [item['name'] for item in top_fabric_list],
            'orders': [item['orders'] for item in top_fabric_list],
            'quantities': [round(item['qty'], 2) for item in top_fabric_list],
        }

        # Floor & Machine Activity
        log_domain = [('company_id', '=', company_id)] + since_create
        logs = Log.search(log_domain)
        running_logs = logs.filtered(lambda log: log.state == 'running')
        paused_logs = logs.filtered(lambda log: log.state == 'paused')
        total_logged_hours = round(sum(logs.mapped('duration_hours')), 2)

        break_domain = [('company_id', '=', company_id)] + since_create
        breaks = Break.search(break_domain)
        total_break_minutes = round(sum(breaks.mapped('duration_minutes')), 1)
        reason_counts = Counter(b.reason_id.name for b in breaks if b.reason_id)
        top_break_reason = reason_counts.most_common(1)[0][0] if reason_counts else self.env._('None')

        # Quality & Wastage
        logged_mos = tracked_mos.filtered(lambda m: m.total_logged_qty > 0)
        total_logged_qty = round(sum(tracked_mos.mapped('total_logged_qty')), 2)
        total_waste_qty = round(sum(tracked_mos.mapped('total_waste_qty')), 2)
        avg_process_loss = (
            round(sum(logged_mos.mapped('process_loss_pct')) / len(logged_mos), 2)
            if logged_mos
            else 0.0
        )

        return {
            'kpis': {
                'active_programmes': len(active_programs),
                'draft_programmes': len(draft_programs),
                'done_programmes': len(done_programs),
                'active_orders': len(active_mos),
                'late_orders': len(late_mos),
                'completed_qty': completed_qty,
                'completed_orders': completed_count,
                'completion_rate': completion_rate,
                'shortage_requisitions': len(shortage_reqs),
                'pending_requisitions': len(pending_reqs),
            },
            'charts': {
                'order_status': status_chart,
                'top_fabrics': top_fabrics,
            },
            'programmes': {
                'total_planned_qty': total_planned_qty,
                'allocated_qty': allocated_qty,
                'unsplit_qty': unsplit_qty,
                'allocation_pct': allocation_pct,
                'in_progress_count': len(in_progress_programs),
                'confirmed_count': len(confirmed_programs),
                'weft_count': weft_count,
                'warp_count': warp_count,
            },
            'floor': {
                'running_machines': len(running_logs),
                'paused_logs': len(paused_logs),
                'total_logged_hours': total_logged_hours,
                'total_break_minutes': total_break_minutes,
                'top_break_reason': top_break_reason,
            },
            'wastage': {
                'total_logged_qty': total_logged_qty,
                'total_waste_qty': total_waste_qty,
                'avg_process_loss': avg_process_loss,
            },
            'domains': {
                'all_programmes': prog_domain,
                'active_programmes': prog_domain + [('state', 'in', ('confirmed', 'in_progress'))],
                'confirmed_programmes': prog_domain + [('state', '=', 'confirmed')],
                'in_progress_programmes': prog_domain + [('state', '=', 'in_progress')],
                'active_orders': base_mo_domain + [('state', 'in', ('confirmed', 'progress', 'to_close'))],
                'completed_orders': base_mo_domain + [('state', '=', 'done')],
                'pending_requisitions': req_domain,
                'running_logs': log_domain + [('state', '=', 'running')],
                'paused_logs': log_domain + [('state', '=', 'paused')],
                'machine_breaks': break_domain,
                'logged_orders': base_mo_domain + [('total_logged_qty', '>', 0)],
            },
        }
