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
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .common import KnittingTestCommon


@tagged('post_install', '-at_install')
class TestKnittingRequisitionAndShortage(KnittingTestCommon):

    def test_01_material_requisition_lifecycle(self):
        req = self.env['knitting.material.requisition'].create({
            'line_ids': [],
        })
        self.assertNotEqual(req.name, 'New')
        self.assertEqual(req.state, 'draft')

        with self.assertRaises(UserError):
            req.action_submit()

        with self.assertRaises(ValidationError):
            self.env['knitting.material.requisition.line'].create({
                'requisition_id': req.id,
                'product_id': self.yarn_lycra.id,
                'requested_qty': 0.0,
                'uom_id': self.kg_uom.id,
            })

        self._add_stock(self.yarn_lycra, 30.0)
        line = self.env['knitting.material.requisition.line'].create({
            'requisition_id': req.id,
            'product_id': self.yarn_lycra.id,
            'requested_qty': 50.0,
            'uom_id': self.kg_uom.id,
        })
        self.assertAlmostEqual(line.shortage_qty, 20.0, places=2)
        self.assertTrue(req.has_shortage)

        req.action_submit()
        self.assertEqual(req.state, 'submitted')

        # Cannot create shortage PO before approval
        with self.assertRaises(UserError):
            req.action_create_shortage_po()

        req.action_approve()
        self.assertEqual(req.state, 'approved')
        self.assertEqual(req.approved_by, self.env.user)

        req.action_issue()
        self.assertEqual(req.state, 'issued')
        self.assertTrue(req.picking_id)
        self.assertIn(req.picking_id.state, ('confirmed', 'assigned'))

        with self.assertRaises(UserError):
            req.action_cancel()

    def test_02_requisition_cancel_reset_and_shortage_po(self):
        req = self.env['knitting.material.requisition'].create({
            'line_ids': [Command.create({
                'product_id': self.yarn_lycra.id,
                'requested_qty': 25.0,
                'uom_id': self.kg_uom.id,
            })],
        })
        req.action_submit()
        req.action_approve()
        req.action_create_shortage_po()
        self.assertEqual(req.purchase_order_count, 1)
        po = req.purchase_order_ids
        self.assertEqual(po.partner_id, self.vendor)
        self.assertEqual(po.order_line.product_qty, 25.0)
        self.assertTrue(po.is_material_po)

        req.action_cancel()
        self.assertEqual(req.state, 'cancelled')
        req.action_reset_draft()
        self.assertEqual(req.state, 'draft')
        self.assertFalse(req.approved_by)

    def test_03_receipt_gated_mo_created_on_po_receipt_validation(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'True')

        # Use non-lot-tracked yarn so receipt picking validates without manual lot entry
        prog = self._create_program(
            planned_qty=50.0,
            yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_lycra.id,
                'yarn_pct': 100.0,
                'required_qty': 51.0,
                'uom_id': self.kg_uom.id,
            })],
        )
        prog.action_confirm()
        self.assertEqual(prog.state, 'confirmed')
        self.assertEqual(prog.purchase_order_count, 1)
        self.assertTrue(prog.awaiting_po_receipt)

        # Blocked from creating MO manually while awaiting PO receipt
        with self.assertRaises(UserError):
            prog.action_create_knitting_order()

        po = prog.purchase_order_ids
        self.assertEqual(po.knitting_program_id, prog)
        po.button_confirm()
        picking = po.picking_ids
        self.assertTrue(picking)
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()

        self.assertEqual(picking.state, 'done')
        self.assertEqual(prog.production_count, 1)
        self.assertEqual(po.knitting_production_id, prog.production_ids)
        self.assertEqual(po.knitting_production_count, 1)

        # Verify stock.move._adjust_procure_method forces make_to_stock when PO is linked
        raw_move = prog.production_ids.move_raw_ids
        raw_move._adjust_procure_method()
        self.assertEqual(raw_move.procure_method, 'make_to_stock')

    def test_04_transfer_keeps_internal_stock_for_knitting_order(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'True')
        floor_loc = self.env['stock.location'].create({
            'name': 'Knitting Floor',
            'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id,
        })
        prog = self._create_program(
            planned_qty=20.0,
            yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_lycra.id,
                'yarn_pct': 100.0,
                'required_qty': 20.0,
                'uom_id': self.kg_uom.id,
            })],
        )
        req = self.env['knitting.material.requisition'].create({
            'program_id': prog.id,
            'dest_location_id': floor_loc.id,
            'line_ids': [Command.create({
                'product_id': self.yarn_lycra.id,
                'requested_qty': 20.0,
                'uom_id': self.kg_uom.id,
            })],
        })
        self.assertEqual(req.dest_location_id.usage, 'internal')
        req.action_submit()
        req.action_approve()

        # Simulate purchasing/receiving the required quantity into WH/Stock before transfer
        self._add_stock(self.yarn_lycra, 20.0)
        self.assertAlmostEqual(req.line_ids.available_qty, 20.0, places=2)

        req.action_issue()
        for move in req.picking_id.move_ids:
            move.quantity = move.product_uom_qty
        req.picking_id.button_validate()
        self.assertEqual(req.picking_id.state, 'done')

        # Stock remains in internal inventory and shortage stays 0 after transfer
        self.yarn_lycra.invalidate_recordset(['qty_available'])
        self.assertAlmostEqual(req.line_ids.available_qty, 20.0, places=2)
        self.assertAlmostEqual(req.line_ids.shortage_qty, 0.0, places=2)

        # Knitting Order created from program sources from the requisition destination location
        prog.action_confirm()
        prog.action_create_knitting_order()
        mo = prog.production_ids[:1]
        self.assertEqual(mo.location_src_id, floor_loc)
        self.assertEqual(mo.move_raw_ids.location_id, floor_loc)
        mo.action_confirm()
        mo.action_assign()
        self.assertEqual(mo.components_availability_state, 'available')
