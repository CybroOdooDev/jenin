# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTextilePurchase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.warehouse._ensure_material_qc_setup()

        cls.supplier = cls.env['res.partner'].create({
            'name': 'Arvind Yarn Mills',
            'is_vendors': True,
        })
        cls.non_supplier = cls.env['res.partner'].create({
            'name': 'Metro Garment Buyer',
            'is_customer': True,
            'is_vendors': False,
        })
        cls.broker = cls.env['res.partner'].create({
            'name': 'Shree Textile Brokers',
            'is_broker': True,
        })
        cls.transporter = cls.env['res.partner'].create({
            'name': 'FastFreight Logistics',
            'is_transporter': True,
        })

        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.yarn_material = cls.env['product.template'].create({
            'name': '40s Combed Cotton Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.finished_product = cls.env['product.template'].create({
            'name': 'Men Polo Shirt',
            'is_material': False,
            'type': 'consu',
            'is_storable': True,
            'purchase_ok': True,
        }).product_variant_id

        cls.lot_fabric_tmpl = cls.env['product.template'].create({
            'name': 'Dyed Single Jersey',
            'is_material': True,
            'material_type': 'finished_fabric',
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        })
        cls.lot_fabric = cls.lot_fabric_tmpl.product_variant_id

    def test_01_material_defaults_and_warehouse_setup(self):
        self.assertTrue(self.yarn_material.is_storable)
        self.assertTrue(self.yarn_material.purchase_ok)
        self.assertTrue(self.warehouse.material_qc_location_id)
        self.assertNotEqual(self.warehouse.material_qc_location_id, self.warehouse.lot_stock_id)
        self.assertFalse(
            self.warehouse.material_qc_location_id._child_of(self.warehouse.lot_stock_id),
            'Quality Check Centre must stay separate from regular Inventory stock location.',
        )

    def test_02_material_po_constraints(self):
        po_bad_vendor = self.env['purchase.order'].create({
            'partner_id': self.non_supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 10.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 250.0,
            })],
        })
        with self.assertRaises(UserError):
            po_bad_vendor.button_confirm()

        po_bad_product = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.finished_product.id,
                'product_qty': 5.0,
                'price_unit': 500.0,
            })],
        })
        with self.assertRaises(UserError):
            po_bad_product.button_confirm()

    def test_03_partial_pass_and_return_updates_stock_and_qty_received(self):
        po = self.env['purchase.order'].with_context(default_is_material_po=True).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'broker_id': self.broker.id,
            'transporter_id': self.transporter.id,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 100.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 200.0,
                'shade_lot_ref': 'LOT-2026-01',
            })],
        })
        self.assertEqual(po.picking_type_id, self.warehouse.material_qc_in_type_id)

        po.button_confirm()
        self.assertEqual(po.state, 'purchase')
        self.assertEqual(len(po.picking_ids), 1)

        receipt = po.picking_ids
        self.assertEqual(receipt.location_dest_id, self.warehouse.material_qc_location_id)
        self.assertEqual(receipt.transporter_id, self.transporter)

        receipt.move_ids.quantity = 100.0
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')

        # Items sit in Quality Check Centre, NOT Inventory yet
        qc_qty = self.env['stock.quant']._get_available_quantity(
            self.yarn_material, self.warehouse.material_qc_location_id
        )
        inv_qty = self.env['stock.quant']._get_available_quantity(
            self.yarn_material, self.warehouse.lot_stock_id
        )
        self.assertEqual(qc_qty, 100.0)
        self.assertEqual(inv_qty, 0.0)

        # QC record was created automatically
        self.assertEqual(len(receipt.material_qc_ids), 1)
        qc = receipt.material_qc_ids
        self.assertEqual(qc.state, 'pending')
        self.assertEqual(len(qc.line_ids), 1)

        # 70 kg pass, 30 kg fail
        qc.line_ids.write({
            'passed_qty': 70.0,
            'failed_qty': 30.0,
            'fail_reason': 'shade',
        })
        qc.action_validate_qc()

        self.assertEqual(qc.state, 'done')
        self.assertEqual(qc.result, 'partial')
        self.assertEqual(qc.pass_picking_id.state, 'done')
        self.assertEqual(qc.return_picking_id.state, 'assigned')

        # Passed 70 kg is now in Inventory; failed 30 kg is physically in QC Centre and reserved for return
        inv_qty_after = self.env['stock.quant']._get_available_quantity(
            self.yarn_material, self.warehouse.lot_stock_id
        )
        qc_quants_after = self.env['stock.quant']._gather(
            self.yarn_material, self.warehouse.material_qc_location_id
        )
        qc_on_hand_after = sum(qc_quants_after.mapped('quantity'))
        qc_reserved_after = sum(qc_quants_after.mapped('reserved_quantity'))
        self.assertEqual(inv_qty_after, 70.0)
        self.assertEqual(qc_on_hand_after, 30.0)
        self.assertEqual(qc_reserved_after, 30.0)

        # Complete return of failed 30 kg to vendor
        qc.action_complete_return()
        self.assertEqual(qc.return_picking_id.state, 'done')

        qc_quants_final = self.env['stock.quant']._gather(
            self.yarn_material, self.warehouse.material_qc_location_id
        )
        self.assertEqual(sum(qc_quants_final.mapped('quantity')), 0.0)
        self.assertEqual(po.order_line.qty_received, 70.0)

    def test_04_lot_tracked_pass_and_fail_split(self):
        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.lot_fabric.id,
                'product_qty': 80.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 350.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        move = receipt.move_ids
        move.move_line_ids.unlink()
        self.env['stock.move.line'].create([
            {
                'move_id': move.id,
                'picking_id': receipt.id,
                'product_id': self.lot_fabric.id,
                'uom_id': self.kg_uom.id,
                'location_id': receipt.location_id.id,
                'location_dest_id': receipt.location_dest_id.id,
                'lot_name': 'DYE-LOT-A',
                'quantity': 50.0,
                'picked': True,
                'company_id': self.company.id,
            },
            {
                'move_id': move.id,
                'picking_id': receipt.id,
                'product_id': self.lot_fabric.id,
                'uom_id': self.kg_uom.id,
                'location_id': receipt.location_id.id,
                'location_dest_id': receipt.location_dest_id.id,
                'lot_name': 'DYE-LOT-B',
                'quantity': 30.0,
                'picked': True,
                'company_id': self.company.id,
            },
        ])
        receipt.button_validate()

        qc = receipt.material_qc_ids
        self.assertEqual(len(qc.line_ids), 2)
        lot_a_line = qc.line_ids.filtered(lambda l: l.lot_id.name == 'DYE-LOT-A')
        lot_b_line = qc.line_ids.filtered(lambda l: l.lot_id.name == 'DYE-LOT-B')
        lot_b_line.write({'passed_qty': 0.0, 'failed_qty': 30.0, 'fail_reason': 'damage'})

        qc.action_validate_qc()
        qc.action_complete_return()

        lot_a_stock = self.env['stock.quant']._get_available_quantity(
            self.lot_fabric, self.warehouse.lot_stock_id, lot_id=lot_a_line.lot_id
        )
        lot_b_stock = self.env['stock.quant']._get_available_quantity(
            self.lot_fabric, self.warehouse.lot_stock_id, lot_id=lot_b_line.lot_id
        )
        self.assertEqual(lot_a_stock, 50.0)
        self.assertEqual(lot_b_stock, 0.0)
        self.assertEqual(po.order_line.qty_received, 50.0)

    def test_05_qc_quantity_constraint(self):
        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 20.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 100.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        receipt.move_ids.quantity = 20.0
        receipt.move_ids.picked = True
        receipt.button_validate()

        qc = receipt.material_qc_ids
        with self.assertRaises(ValidationError):
            qc.line_ids.write({'passed_qty': 15.0, 'failed_qty': 10.0})

    def test_06_optional_manager_approval_and_pass_all(self):
        buyer = self.env['res.users'].create({
            'name': 'Textile Buyer',
            'login': 'textile_buyer_test',
            'email': 'buyer@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_user').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        manager = self.env['res.users'].create({
            'name': 'Textile Purchase Manager',
            'login': 'textile_manager_test',
            'email': 'manager@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_manager').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        qc_inspector = self.env['res.users'].create({
            'name': 'Textile QC Inspector',
            'login': 'textile_qc_test',
            'email': 'qc@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('textile_purchase.group_textile_qc_inspector').id,
            ])],
        })
        self.company.write({
            'po_double_validation': 'two_step',
            'po_double_validation_amount': 1000.0,
        })

        po = self.env['purchase.order'].with_user(buyer).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 25.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 200.0,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'to approve')

        # Purchase manager approves the order
        po.with_user(manager).button_approve()
        self.assertEqual(po.state, 'purchase')

        receipt = po.picking_ids.with_user(qc_inspector)
        receipt.move_ids.quantity = 25.0
        receipt.move_ids.picked = True
        receipt.button_validate()

        qc = receipt.material_qc_ids.with_user(qc_inspector)
        qc.action_fail_all()
        self.assertEqual(qc.line_ids.passed_qty, 0.0)
        self.assertEqual(qc.line_ids.failed_qty, 25.0)
        qc.action_pass_all()
        self.assertEqual(qc.line_ids.passed_qty, 25.0)
        self.assertEqual(qc.line_ids.failed_qty, 0.0)
        qc.action_validate_qc()

        self.assertEqual(qc.result, 'passed')
        self.assertEqual(qc.inspector_id, qc_inspector)
        self.assertFalse(qc.return_picking_id)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn_material, self.warehouse.lot_stock_id),
            25.0,
        )

