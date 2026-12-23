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
from datetime import datetime

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSpinningCoverage(TransactionCase):
    """Cover secondary workflows, actions, timers, shortages, and validations."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')

        cls.vendor = cls.env['res.partner'].create({
            'name': 'Coverage Fiber Vendor',
        })
        cls.yarn = cls.env['product.template'].create({
            'name': 'Coverage Spun Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.fiber = cls.env['product.template'].create({
            'name': 'Coverage Raw Fiber',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
            'seller_ids': [
                Command.create({
                    'partner_id': cls.vendor.id,
                    'price': 5.0,
                }),
            ],
        }).product_variant_id
        cls.byproduct = cls.env['product.template'].create({
            'name': 'Coverage Usable Waste',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Coverage Ring Frame',
            'spinning_stage': 'ring_spinning',
            'max_capacity': 100.0,
            'company_id': cls.company.id,
        })
        cls.operator = cls.env['hr.employee'].create({
            'name': 'Coverage Spinning Operator',
            'company_id': cls.company.id,
        })

    def _make_plan(self, planned_qty=100.0, **extra):
        vals = {
            'yarn_id': self.yarn.id,
            'planned_qty': planned_qty,
            'uom_id': self.kg_uom.id,
            'realization_percent': 80.0,
            'mixing_line_ids': [
                Command.create({
                    'fiber_id': self.fiber.id,
                    'blend_percent': 100.0,
                    'waste_percent': 5.0,
                }),
            ],
            'byproduct_line_ids': [
                Command.create({
                    'product_id': self.byproduct.id,
                    'waste_percent': 10.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'stage': 'ring_spinning',
                    'name': 'Ring Spinning',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 60.0,
                }),
            ],
        }
        vals.update(extra)
        return self.env['textile.spinning.plan'].create(vals)

    def test_01_plan_schedule_batches_and_byproducts(self):
        """Scheduling, batch generation, byproduct compute, and cancel/reset work."""
        plan = self._make_plan(planned_qty=250.0)
        self.assertGreater(plan.byproduct_line_ids.quantity, 0.0)

        with self.assertRaises(UserError):
            plan.action_generate_batches()

        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'True')
        plan.action_generate_batches()
        self.assertEqual(len(plan.batch_line_ids), 3)
        self.assertAlmostEqual(sum(plan.batch_line_ids.mapped('batch_qty')), 250.0)

        plan.action_schedule_stages()
        self.assertTrue(plan.operation_line_ids.date_start)
        self.assertTrue(plan.operation_line_ids.date_finished)

        plan.operation_line_ids.date_start = datetime(2026, 12, 21, 8, 0, 0)
        plan.operation_line_ids._onchange_schedule_dates()
        self.assertTrue(plan.operation_line_ids.date_finished)

        plan.action_confirm()
        self.assertEqual(plan.state, 'confirmed')
        self.assertEqual(len(plan.production_ids), 3)

        action_mos = plan.action_view_production()
        self.assertEqual(action_mos['res_model'], 'mrp.production')
        self.assertEqual(action_mos['view_mode'], 'list,form')

        with self.assertRaises(UserError):
            plan.action_reset_to_draft()

        plan.action_cancel()
        self.assertEqual(plan.state, 'cancelled')
        plan.action_reset_to_draft()
        self.assertEqual(plan.state, 'draft')

    def test_02_plan_requisition_issue_and_po_flows(self):
        """Material requisition issuance, shortage PO, print slip, and view actions."""
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'True')
        plan = self._make_plan(planned_qty=100.0)
        req_action = plan.action_create_material_requisition()
        self.assertEqual(req_action['res_model'], 'textile.spinning.material.requisition')
        req = self.env['textile.spinning.material.requisition'].browse(req_action['res_id'])

        view_req = plan.action_view_material_requisitions()
        self.assertEqual(view_req['res_id'], req.id)

        req.line_ids._onchange_product_id()
        req.action_submit()
        req.action_approve()

        # Without stock, creating a PO covers the shortage
        po_action = req.action_create_purchase_order()
        self.assertEqual(po_action['res_model'], 'purchase.order')
        self.assertEqual(req.purchase_count, 1)
        self.assertEqual(req.action_view_purchases()['res_model'], 'purchase.order')

        # Put stock in source location and issue materials
        self.env['stock.quant']._update_available_quantity(
            self.fiber, req.source_location_id, 500.0
        )
        self.env['stock.quant'].flush_model()
        self.fiber.invalidate_recordset(['free_qty', 'qty_available'])
        req.line_ids.invalidate_recordset(['available_qty'])
        if req.source_location_id == req.dest_location_id:
            alt_loc = self.env['stock.location'].create({
                'name': 'Coverage Spinning Floor',
                'usage': 'internal',
                'company_id': self.company.id,
            })
            req.dest_location_id = alt_loc
        if not self.env['stock.picking.type'].search([
            ('code', '=', 'internal'),
            ('company_id', '=', self.company.id),
        ], limit=1):
            self.env['stock.picking.type'].create({
                'name': 'Coverage Internal Transfers',
                'code': 'internal',
                'sequence_code': 'CINT',
                'company_id': self.company.id,
                'default_location_src_id': req.source_location_id.id,
                'default_location_dest_id': req.dest_location_id.id,
            })
        issue_action = req.action_issue_materials()
        self.assertEqual(issue_action['res_model'], 'stock.picking')
        self.assertEqual(req.state, 'issued')
        self.assertEqual(req.action_view_pickings()['res_model'], 'stock.picking')

        slip_action = req.action_print_slip()
        self.assertTrue(slip_action)

    def test_03_plan_waiting_material_and_shortage_po(self):
        """Confirming a plan with material shortage creates a PO and tracks it."""
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'True')
        plan = self._make_plan(planned_qty=100.0)
        plan.action_confirm()
        self.assertEqual(plan.state, 'waiting_material')
        self.assertTrue(plan.purchase_ids)
        po_action = plan.action_view_purchase_orders()
        self.assertEqual(po_action['res_model'], 'purchase.order')

    def test_04_shift_timers_constraints_and_onchanges(self):
        """Shift entry Start/Pause/Stop/Confirm/Reset and negative constraints."""
        plan = self._make_plan(planned_qty=80.0)
        plan.action_confirm()
        mo = plan.production_id

        entry = self.env['textile.spinning.shift.entry'].create({
            'production_id': mo.id,
            'workcenter_id': self.workcenter.id,
            'operator_id': self.operator.id,
            'shift': 'shift_a',
        })
        entry._onchange_production_id()
        if mo.workorder_ids:
            entry.workorder_id = mo.workorder_ids[0]
            entry._onchange_workorder_id()

        entry.action_start()
        self.assertEqual(entry.state, 'running')
        entry.action_pause()
        self.assertEqual(entry.state, 'paused')
        entry.action_start()
        entry.action_stop()
        self.assertTrue(entry.end_time)

        entry.write({'produced_qty': 80.0, 'waste_qty': 2.0, 'downtime_minutes': 5.0})
        entry.action_confirm()
        self.assertEqual(entry.state, 'confirmed')

        entry.action_reset_to_draft()
        self.assertEqual(entry.state, 'draft')

        with self.assertRaises(ValidationError):
            entry.write({'produced_qty': -5.0})

    def test_05_mrp_production_direct_and_workorder_start(self):
        """Direct spinning MO auto-creates workorders, checks operator, and cancels cleanly."""
        mo = self.env['mrp.production'].create({
            'product_id': self.yarn.id,
            'product_qty': 50.0,
            'product_uom_id': self.kg_uom.id,
            'is_spinning_order': True,
        })
        mo.action_confirm()
        self.assertTrue(mo.workorder_ids)

        with self.assertRaises(UserError):
            mo.workorder_ids[0].button_start()

        mo.spinning_operator_id = self.operator
        mo.workorder_ids[0].button_start()
        self.assertTrue(mo.spinning_shift_entry_ids)

        shift_action = mo.action_view_spinning_shift_entries()
        self.assertEqual(shift_action['res_model'], 'textile.spinning.shift.entry')

        mo.spinning_shift_entry_ids[0].write({'produced_qty': 50.0})
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')

        mo2 = self.env['mrp.production'].create({
            'product_id': self.yarn.id,
            'product_qty': 30.0,
            'product_uom_id': self.kg_uom.id,
            'is_spinning_order': True,
        })
        mo2.action_confirm()
        mo2.action_cancel()
        self.assertEqual(mo2.state, 'cancel')

    def test_06_dashboard_all_periods_and_requisitions(self):
        """Dashboard helper computes data cleanly across today, week, and all periods."""
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'True')
        for period in ('today', 'week', 'month', 'all'):
            data = self.env['textile.spinning.plan'].get_spinning_dashboard_data(period)
            self.assertEqual(data['period'], period)
            self.assertIn('requisitions', data)

    def test_07_mrp_routing_workcenter_standalone_company(self):
        """Standalone mrp.routing.workcenter computes company without requiring a BoM."""
        routing = self.env['mrp.routing.workcenter'].create({
            'name': 'Standalone Spinning Op',
            'workcenter_id': self.workcenter.id,
        })
        self.assertEqual(routing.company_id, self.company)
