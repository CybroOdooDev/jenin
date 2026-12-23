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

from .spinning_plan import SPINNING_OPERATION_XML_IDS


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Planning',
        copy=False,
        help='Spinning plan associated with this manufacturing order.',
    )
    is_spinning_order = fields.Boolean(
        copy=False,
        help='Identifies manufacturing orders belonging to Spinning Operations.',
    )
    spinning_operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        copy=False,
        help='Operator assigned to run this spinning manufacturing order.',
    )
    spinning_shift_entry_ids = fields.One2many(
        'textile.spinning.shift.entry',
        'production_id',
        string='Spinning Shift Entries',
    )
    spinning_shift_entry_count = fields.Integer(
        string='Shift Entries',
        compute='_compute_spinning_shift_totals',
    )
    total_spinning_shift_produced_qty = fields.Float(
        string='Total Shift Produced',
        compute='_compute_spinning_shift_totals',
    )
    total_spinning_shift_waste_qty = fields.Float(
        string='Total Shift Waste',
        compute='_compute_spinning_shift_totals',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('spinning_plan_id'):
                vals['is_spinning_order'] = True
        return super().create(vals_list)

    @api.depends(
        'spinning_shift_entry_ids.produced_qty',
        'spinning_shift_entry_ids.waste_qty',
        'spinning_shift_entry_ids.state',
    )
    def _compute_spinning_shift_totals(self):
        for rec in self:
            confirmed = rec.spinning_shift_entry_ids.filtered(lambda s: s.state == 'confirmed')
            rec.spinning_shift_entry_count = len(rec.spinning_shift_entry_ids)
            rec.total_spinning_shift_produced_qty = sum(confirmed.mapped('produced_qty'))
            rec.total_spinning_shift_waste_qty = sum(confirmed.mapped('waste_qty'))

    def action_view_spinning_shift_entries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Shift Production Entries'),
            'res_model': 'textile.spinning.shift.entry',
            'view_mode': 'list,form,pivot',
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id},
        }

    def _create_default_spinning_shift_entry(self, workorder=False):
        ShiftEntry = self.env['textile.spinning.shift.entry']
        for mo in self:
            if not (mo.is_spinning_order or mo.spinning_plan_id):
                continue
            wo = workorder or ShiftEntry._get_default_workorder(mo)
            if workorder and mo.spinning_shift_entry_ids.filtered(
                lambda s: s.workorder_id == workorder and s.state == 'draft'
            ):
                continue
            if not workorder and mo.spinning_shift_entry_ids.filtered(lambda s: s.state == 'draft'):
                continue
            workcenter = (
                (wo.workcenter_id if wo else False)
                or mo.workorder_ids.mapped('workcenter_id')[:1]
                or mo.spinning_plan_id.operation_line_ids.mapped('workcenter_id')[:1]
            )
            if not workcenter:
                continue
            ShiftEntry.create({
                'date': fields.Date.context_today(mo),
                'shift': 'shift_a',
                'production_id': mo.id,
                'workorder_id': wo.id if wo else False,
                'workcenter_id': workcenter.id,
                'operator_id': mo.spinning_operator_id.id,
                'produced_qty': 0.0,
                'waste_qty': 0.0,
                'downtime_minutes': 0.0,
                'state': 'draft',
            })

    def _prepare_default_spinning_workorders(self):
        self.ensure_one()
        commands = []
        for xml_id in SPINNING_OPERATION_XML_IDS:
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
            if mo.is_spinning_order and not mo.spinning_plan_id and not mo.workorder_ids:
                commands = mo._prepare_default_spinning_workorders()
                if commands:
                    mo.write({'workorder_ids': commands})
                    mo.button_plan()
        return res

    def _check_spinning_operator(self):
        for mo in self:
            if (mo.is_spinning_order or mo.spinning_plan_id) and not mo.spinning_operator_id:
                raise UserError(self.env._(
                    'Please select an Operator on Spinning Order %s before starting production.',
                    mo.name,
                ))

    def action_start(self):
        self._check_spinning_operator()
        res = super().action_start()
        self.filtered(lambda m: m.is_spinning_order or m.spinning_plan_id)._create_default_spinning_shift_entry()
        return res

    def button_mark_done(self):
        for mo in self:
            if mo.is_spinning_order or mo.spinning_plan_id:
                if not any(entry.produced_qty > 0 for entry in mo.spinning_shift_entry_ids):
                    raise UserError(self.env._(
                        'Please enter Produced Qty in Shift Production before producing Spinning Order %s.',
                        mo.name,
                    ))
                draft_entries = mo.spinning_shift_entry_ids.filtered(
                    lambda s: s.state == 'draft' and (s.produced_qty > 0 or s.waste_qty > 0)
                )
                if draft_entries:
                    draft_entries.action_confirm()
        res = super().button_mark_done()
        plans = self.filtered(
            lambda p: p.state == 'done'
            and p.spinning_plan_id
            and p.spinning_plan_id.state == 'confirmed'
        ).mapped('spinning_plan_id')
        done_plans = plans.filtered(
            lambda plan: all(
                mo.state == 'done'
                for mo in plan.production_ids.filtered(lambda m: m.state != 'cancel')
            )
        )
        if done_plans:
            done_plans.write({'state': 'done'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        if not self.env.context.get('skip_spinning_plan_cancel'):
            plans = self.filtered(
                lambda p: p.state == 'cancel'
                and p.spinning_plan_id
                and p.spinning_plan_id.state in ('confirmed', 'waiting_material')
            ).mapped('spinning_plan_id')
            cancel_plans = plans.filtered(
                lambda plan: all(mo.state == 'cancel' for mo in plan.production_ids)
            )
            if cancel_plans:
                cancel_plans.write({'state': 'cancelled'})
        return res


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    def button_start(self, raise_on_invalid_state=False):
        for wo in self:
            if wo.production_id and (wo.production_id.is_spinning_order or wo.production_id.spinning_plan_id):
                wo.production_id._check_spinning_operator()
        res = super().button_start(raise_on_invalid_state=raise_on_invalid_state)
        for wo in self:
            if wo.production_id and (wo.production_id.is_spinning_order or wo.production_id.spinning_plan_id):
                wo.production_id._create_default_spinning_shift_entry(workorder=wo)
        return res
