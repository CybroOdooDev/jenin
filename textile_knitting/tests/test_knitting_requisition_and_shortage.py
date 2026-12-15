# -*- coding: utf-8 -*-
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
        self.env['ir.config_parameter'].sudo().set_bool('textile_base.enable_material_requisition', False)
        self.env['ir.config_parameter'].sudo().set_bool('textile_base.create_mo_on_receipt', True)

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
