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
from odoo.exceptions import UserError

from .production_planning import WEAVING_OPERATION_XML_IDS


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    production_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        copy=False,
        help='Production planning record associated with this manufacturing order.',
    )
    is_weaving_order = fields.Boolean(
        copy=False,
        help='Identifies manufacturing orders belonging to Weaving Operations.',
    )
    weaving_operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        copy=False,
        help='Operator assigned to run this weaving manufacturing order.',
    )
    shift_entry_ids = fields.One2many(
        'textile.weaving.shift.entry',
        'production_id',
        string='Shift Production Entries',
    )
    shift_entry_count = fields.Integer(
        string='Shift Entries',
        compute='_compute_shift_totals',
    )
    total_shift_produced_qty = fields.Float(
        string='Total Shift Produced',
        compute='_compute_shift_totals',
    )
    total_shift_waste_qty = fields.Float(
        string='Total Shift Waste',
        compute='_compute_shift_totals',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('production_planning_id'):
                vals['is_weaving_order'] = True
        return super().create(vals_list)

    def _get_final_weaving_workorder(self):
        """Return the final weaving work order whose output represents finished fabric."""
        self.ensure_one()
        ordered = self.workorder_ids.sorted(key=lambda w: (w.sequence, w.id))
        if not ordered:
            return ordered
        weaving_wos = ordered.filtered(
            lambda w: 'weav' in (w.name or '').lower() or 'loom' in (w.name or '').lower()
        )
        return (weaving_wos or ordered)[-1:]

    @api.depends(
        'shift_entry_ids.produced_qty',
        'shift_entry_ids.waste_qty',
        'shift_entry_ids.state',
        'shift_entry_ids.workorder_id',
        'workorder_ids.sequence',
        'workorder_ids.name',
    )
    def _compute_shift_totals(self):
        for rec in self:
            confirmed = rec.shift_entry_ids.filtered(lambda s: s.state == 'confirmed')
            final_wo = rec._get_final_weaving_workorder()
            final_confirmed = confirmed.filtered(
                lambda s: not s.workorder_id or s.workorder_id == final_wo
            )
            rec.shift_entry_count = len(rec.shift_entry_ids)
            rec.total_shift_produced_qty = sum(final_confirmed.mapped('produced_qty'))
            rec.total_shift_waste_qty = sum(confirmed.mapped('waste_qty'))

    def action_view_shift_entries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Shift Production Entries'),
            'res_model': 'textile.weaving.shift.entry',
            'view_mode': 'list,form,pivot',
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id},
        }

    def _create_default_shift_entry(self, workorder=False):
        ShiftEntry = self.env['textile.weaving.shift.entry']
        for mo in self:
            if not (mo.is_weaving_order or mo.production_planning_id):
                continue
            wo = workorder or ShiftEntry._get_default_workorder(mo)
            if workorder and mo.shift_entry_ids.filtered(
                lambda s: s.workorder_id == workorder and s.state == 'draft'
            ):
                continue
            if not workorder and mo.shift_entry_ids.filtered(lambda s: s.state == 'draft'):
                continue
            workcenter = (
                (wo.workcenter_id if wo else False)
                or mo.workorder_ids.mapped('workcenter_id')[:1]
                or mo.production_planning_id.operation_line_ids.mapped('workcenter_id')[:1]
            )
            if not workcenter:
                continue
            ShiftEntry.create({
                'date': fields.Date.context_today(mo),
                'shift': 'shift_a',
                'production_id': mo.id,
                'workorder_id': wo.id if wo else False,
                'workcenter_id': workcenter.id,
                'operator_id': mo.weaving_operator_id.id,
                'produced_qty': 0.0,
                'waste_qty': 0.0,
                'downtime_minutes': 0.0,
                'state': 'draft',
            })

    def _prepare_default_weaving_workorders(self):
        self.ensure_one()
        commands = []
        for xml_id in WEAVING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation or not operation.workcenter_id:
                continue
            commands.append(fields.Command.create({
                'name': operation.name,
                'workcenter_id': operation.workcenter_id.id,
                'operation_id': operation.id,
                'sequence': operation.sequence,
                'duration_expected': operation.time_cycle or operation.time_cycle_manual,
            }))
        return commands

    def action_confirm(self):
        res = super().action_confirm()
        for mo in self:
            if mo.is_weaving_order and not mo.production_planning_id and not mo.workorder_ids:
                commands = mo._prepare_default_weaving_workorders()
                if commands:
                    mo.write({'workorder_ids': commands})
                    mo.button_plan()
        return res

    def _check_weaving_operator(self):
        for mo in self:
            if (mo.is_weaving_order or mo.production_planning_id) and not mo.weaving_operator_id:
                raise UserError(self.env._(
                    'Please select an Operator on Weaving Order %s before starting production.',
                    mo.name,
                ))

    def action_start(self):
        self._check_weaving_operator()
        res = super().action_start()
        self.filtered(lambda m: m.is_weaving_order or m.production_planning_id)._create_default_shift_entry()
        return res

    def button_mark_done(self):
        for mo in self:
            if mo.is_weaving_order or mo.production_planning_id:
                unfinished_wos = mo.workorder_ids.filtered(
                    lambda w: w.state not in ('done', 'cancel')
                )
                if unfinished_wos:
                    raise UserError(self.env._(
                        'Cannot produce Weaving Order %(mo)s while work order(s) %(wos)s are not completed.',
                        mo=mo.name,
                        wos=', '.join(unfinished_wos.mapped('name')),
                    ))
                final_wo = mo._get_final_weaving_workorder()
                final_entries = mo.shift_entry_ids.filtered(
                    lambda s: not s.workorder_id or s.workorder_id == final_wo
                )
                if not any(entry.produced_qty > 0 for entry in final_entries):
                    raise UserError(self.env._(
                        'Please enter Produced Qty in Shift Production for the final '
                        'Weaving operation before producing Weaving Order %s.',
                        mo.name,
                    ))
                draft_entries = mo.shift_entry_ids.filtered(
                    lambda s: s.state == 'draft' and (s.produced_qty > 0 or s.waste_qty > 0)
                )
                if draft_entries:
                    draft_entries.action_confirm()
        res = super().button_mark_done()
        plannings = self.filtered(
            lambda p: p.state == 'done'
            and p.production_planning_id
            and p.production_planning_id.state == 'confirmed'
        ).mapped('production_planning_id')
        done_plannings = plannings.filtered(
            lambda plan: all(
                mo.state == 'done'
                for mo in plan.production_ids.filtered(lambda m: m.state != 'cancel')
            )
        )
        if done_plannings:
            done_plannings.write({'state': 'done'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_production_planning_cancel'):
            plannings = self.filtered(
                lambda p: p.state == 'cancel'
                and p.production_planning_id
                and p.production_planning_id.state in ('confirmed', 'waiting_material')
            ).mapped('production_planning_id')
            cancel_plannings = plannings.filtered(
                lambda plan: all(mo.state == 'cancel' for mo in plan.production_ids)
            )
            if cancel_plannings:
                cancel_plannings.write({'state': 'cancelled'})
        return res


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    def _check_previous_workorders_done(self):
        """Ensure weaving work orders are started strictly in sequence."""
        for wo in self:
            mo = wo.production_id
            if not mo or not (mo.is_weaving_order or mo.production_planning_id):
                continue
            earlier_wos = mo.workorder_ids.filtered(
                lambda w: w.id != wo.id and (w.sequence, w.id) < (wo.sequence, wo.id)
            )
            blocking_wos = (wo.blocked_by_workorder_ids | earlier_wos).filtered(
                lambda w: w.state not in ('done', 'cancel')
            )
            if blocking_wos:
                first_blocking = blocking_wos.sorted(key=lambda w: (w.sequence, w.id))[0]
                raise UserError(self.env._(
                    'Cannot start "%(current)s" before "%(previous)s" is completed.',
                    current=wo.name,
                    previous=first_blocking.name,
                ))

    def button_start(self, raise_on_invalid_state=False):
        for wo in self:
            if wo.production_id and (wo.production_id.is_weaving_order or wo.production_id.production_planning_id):
                wo.production_id._check_weaving_operator()
        self._check_previous_workorders_done()
        res = super().button_start(raise_on_invalid_state=raise_on_invalid_state)
        for wo in self:
            if wo.production_id and (wo.production_id.is_weaving_order or wo.production_id.production_planning_id):
                wo.production_id._create_default_shift_entry(workorder=wo)
        return res