# -*- coding: utf-8 -*-
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTextileQuality(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.warehouse._ensure_material_qc_setup()

        cls.supplier = cls.env['res.partner'].create({
            'name': 'Quality Test Spinning Mills',
            'is_vendors': True,
        })
        cls.transporter = cls.env['res.partner'].create({
            'name': 'QC Logistics',
            'is_transporter': True,
        })
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.yarn = cls.env['product.template'].create({
            'name': 'QC Combed Cotton Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.lot_fabric = cls.env['product.template'].create({
            'name': 'QC Lot Dyed Fabric',
            'is_material': True,
            'material_type': 'finished_fabric',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.finished_product = cls.env['product.template'].create({
            'name': 'Control Finished Garment',
            'is_material': False,
            'type': 'consu',
            'is_storable': True,
            'purchase_ok': True,
        }).product_variant_id

    def test_01_warehouse_qc_setup(self):
        self.assertTrue(self.warehouse.material_qc_location_id)
        self.assertTrue(self.warehouse.material_qc_in_type_id)
        self.assertTrue(self.warehouse.material_qc_transfer_type_id)
        self.assertFalse(self.warehouse.material_qc_location_id._child_of(self.warehouse.lot_stock_id))

    def test_02_material_po_routing_and_control_non_material_po(self):
        po_material = self.env['purchase.order'].with_context(default_is_material_po=True).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 40.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 240.0,
            })],
        })
        self.assertEqual(po_material.picking_type_id, self.warehouse.material_qc_in_type_id)
        po_material.button_confirm()
        self.assertEqual(po_material.picking_ids.location_dest_id, self.warehouse.material_qc_location_id)
        self.assertTrue(po_material.picking_ids.is_qc_receipt)

        po_regular = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': False,
            'order_line': [Command.create({
                'product_id': self.finished_product.id,
                'product_qty': 10.0,
                'price_unit': 500.0,
            })],
        })
        self.assertEqual(po_regular.picking_type_id, self.warehouse.in_type_id)
        po_regular.button_confirm()
        reg_receipt = po_regular.picking_ids
        self.assertEqual(reg_receipt.location_dest_id, self.warehouse.lot_stock_id)
        self.assertFalse(reg_receipt.is_qc_receipt)

        reg_receipt.move_ids.quantity = 10.0
        reg_receipt.move_ids.picked = True
        reg_receipt.button_validate()
        self.assertFalse(po_regular.material_qc_ids)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.finished_product, self.warehouse.lot_stock_id),
            10.0,
        )

    def test_03_partial_pass_and_vendor_return_updates_po_qty_received(self):
        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'transporter_id': self.transporter.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 100.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 250.0,
            })],
        })
        # Even if created with standard incoming type, Material PO resolves to QC type
        self.assertEqual(po.picking_type_id, self.warehouse.material_qc_in_type_id)
        po.button_confirm()
        receipt = po.picking_ids
        receipt.move_ids.quantity = 100.0
        receipt.move_ids.picked = True
        receipt.button_validate()

        qc = po.material_qc_ids
        self.assertEqual(len(qc), 1)
        self.assertEqual(po.material_qc_count, 1)
        self.assertEqual(qc.purchase_id, po)
        self.assertEqual(qc.picking_id, receipt)
        self.assertEqual(qc.state, 'pending')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            0.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.material_qc_location_id),
            100.0,
        )

        qc.line_ids.write({'passed_qty': 65.0, 'failed_qty': 35.0, 'fail_reason': 'moisture'})
        qc.action_validate_qc()

        self.assertEqual(qc.state, 'done')
        self.assertEqual(qc.result, 'partial')
        self.assertEqual(qc.pass_picking_id.state, 'done')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            65.0,
        )

        qc.action_complete_return()
        self.assertEqual(qc.return_picking_id.state, 'done')
        self.assertEqual(qc.return_picking_id.transporter_id, self.transporter)
        qc_quants = self.env['stock.quant']._gather(self.yarn, self.warehouse.material_qc_location_id)
        self.assertEqual(sum(qc_quants.mapped('quantity')), 0.0)
        self.assertEqual(po.order_line.qty_received, 65.0)
        self.assertEqual(po.action_view_material_qc()['res_id'], qc.id)
        self.assertEqual(qc.action_view_purchase_order()['res_id'], po.id)

    def test_04_lot_tracked_po_split_and_quantity_constraint(self):
        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.lot_fabric.id,
                'product_qty': 60.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 300.0,
                'shade_lot_ref': 'SHADE-LOT-SPLIT',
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
                'lot_name': 'LOT-PASS-01',
                'quantity': 40.0,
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
                'lot_name': 'LOT-FAIL-02',
                'quantity': 20.0,
                'picked': True,
                'company_id': self.company.id,
            },
        ])
        receipt.button_validate()

        qc = po.material_qc_ids
        self.assertEqual(len(qc.line_ids), 2)
        self.assertEqual(qc.line_ids.mapped('purchase_line_id'), po.order_line)

        with self.assertRaises(ValidationError):
            qc.line_ids.filtered(lambda l: l.lot_id.name == 'LOT-PASS-01').write({
                'passed_qty': 50.0,
                'failed_qty': 0.0,
            })

        fail_line = qc.line_ids.filtered(lambda l: l.lot_id.name == 'LOT-FAIL-02')
        fail_line.write({'passed_qty': 0.0, 'failed_qty': 20.0, 'fail_reason': 'damage'})
        qc.action_validate_qc()
        qc.action_complete_return()

        pass_lot = qc.line_ids.filtered(lambda l: l.lot_id.name == 'LOT-PASS-01').lot_id
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.lot_fabric, self.warehouse.lot_stock_id, lot_id=pass_lot),
            40.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.lot_fabric, self.warehouse.lot_stock_id, lot_id=fail_line.lot_id),
            0.0,
        )
        self.assertEqual(po.order_line.qty_received, 40.0)

    def test_05_non_admin_inspector_and_manager_approval(self):
        buyer = self.env['res.users'].create({
            'name': 'Textile Buyer QC',
            'login': 'textile_buyer_qc_test',
            'email': 'buyer_qc@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_user').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        manager = self.env['res.users'].create({
            'name': 'Textile Purchase Manager QC',
            'login': 'textile_manager_qc_test',
            'email': 'manager_qc@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_manager').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        inspector = self.env['res.users'].create({
            'name': 'Textile QC Inspector',
            'login': 'textile_inspector_qc_test',
            'email': 'inspector_qc@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('textile_quality.group_textile_qc_inspector').id,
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
                'product_id': self.yarn.id,
                'product_qty': 50.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 200.0,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'to approve')

        po.with_user(manager).button_approve()
        self.assertEqual(po.state, 'purchase')
        receipt = po.picking_ids
        self.assertEqual(receipt.location_dest_id, self.warehouse.material_qc_location_id)

        receipt.with_user(inspector).move_ids.write({'quantity': 50.0, 'picked': True})
        receipt.with_user(inspector).button_validate()

        qc = po.with_user(buyer).material_qc_ids
        self.assertEqual(len(qc), 1)
        self.assertEqual(qc.state, 'pending')

        qc_as_inspector = qc.with_user(inspector)
        qc_as_inspector.line_ids.write({'passed_qty': 50.0, 'failed_qty': 0.0})
        qc_as_inspector.action_validate_qc()

        self.assertEqual(qc.state, 'done')
        self.assertEqual(qc.result, 'passed')
        self.assertEqual(qc.inspector_id, inspector)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            50.0,
        )

    def test_06_demo_loaders_idempotent(self):
        if not self.env.ref('textile_purchase.demo_material_yarn', raise_if_not_found=False):
            self.skipTest('Demo master materials are not loaded.')
        PurchaseOrder = self.env['purchase.order']
        MaterialQC = self.env['textile.material.qc']

        PurchaseOrder._load_textile_purchase_demo()
        MaterialQC._load_demo_data()

        pending_po = self.env.ref('textile_quality.demo_po_pending_qc')
        partial_po = self.env.ref('textile_quality.demo_po_partial_qc_done')
        self.assertEqual(pending_po.material_qc_ids.state, 'pending')
        self.assertEqual(partial_po.material_qc_ids.state, 'done')
        self.assertEqual(partial_po.material_qc_ids.result, 'partial')

        # Simulate interrupted demo / force-demo re-run (including a PO reverted to draft)
        pending_po.write({'state': 'draft'})
        PurchaseOrder._load_textile_purchase_demo()
        MaterialQC._load_demo_data()

        self.assertEqual(pending_po.state, 'purchase')
        self.assertEqual(pending_po.material_qc_ids.state, 'pending')
        self.assertEqual(partial_po.material_qc_ids.state, 'done')

    def test_07_qcp_passfail_measure_and_blocking_transfer(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')

        self.env['textile.quality.point'].create([
            {
                'title': 'Visual Cone Inspection',
                'team_id': team.id,
                'product_ids': [Command.set([self.finished_product.id])],
                'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
                'measure_on': 'operation',
                'test_type': 'passfail',
                'is_blocking': True,
            },
            {
                'title': 'Carton Gross Weight Check',
                'team_id': team.id,
                'product_ids': [Command.set([self.finished_product.id])],
                'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
                'measure_on': 'product',
                'test_type': 'measure',
                'norm': 100.0,
                'norm_unit': 'kg',
                'tolerance_min': 95.0,
                'tolerance_max': 105.0,
                'is_blocking': True,
            },
        ])

        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'partner_id': self.supplier.id,
            'move_ids': [Command.create({
                'product_id': self.finished_product.id,
                'product_uom_qty': 10.0,
                'uom_id': self.finished_product.uom_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        self.assertEqual(picking.quality_check_count, 2)
        self.assertEqual(picking.quality_check_todo, 2)

        picking.move_ids.write({'quantity': 10.0, 'picked': True})
        with self.assertRaises(UserError):
            picking.button_validate()

        measure_check = picking.quality_check_ids.filtered(lambda c: c.test_type == 'measure')
        measure_check.write({'measure': 102.5})
        measure_check.do_measure()
        self.assertEqual(measure_check.quality_state, 'pass')

        passfail_check = picking.quality_check_ids.filtered(lambda c: c.test_type == 'passfail')
        passfail_check.do_pass()
        self.assertEqual(picking.quality_check_todo, 0)
        self.assertEqual(picking.quality_check_pass, 2)

        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def test_08_measure_tolerance_instructions_and_picture_types(self):
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        qcp_gsm = self.env['textile.quality.point'].create({
            'title': 'Greige Internal Transfer GSM Measure',
            'team_id': lab_team.id,
            'product_ids': [Command.set([self.lot_fabric.id])],
            'picking_type_ids': [Command.set([self.warehouse.int_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'measure',
            'norm': 180.0,
            'norm_unit': 'GSM',
            'tolerance_min': 175.0,
            'tolerance_max': 185.0,
        })
        qcp_instr = self.env['textile.quality.point'].create({
            'title': 'Packaging Label Instructions',
            'team_id': lab_team.id,
            'product_ids': [Command.set([self.lot_fabric.id])],
            'picking_type_ids': [Command.set([self.warehouse.int_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'instructions',
            'note': '<p>Verify barcode and lot label before stock move.</p>',
        })

        transfer = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.int_type_id.id,
            'location_id': self.warehouse.lot_stock_id.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'move_ids': [Command.create({
                'product_id': self.lot_fabric.id,
                'product_uom_qty': 100.0,
                'uom_id': self.kg_uom.id,
                'location_id': self.warehouse.lot_stock_id.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        transfer.action_confirm()
        self.assertEqual(len(transfer.quality_check_ids), 2)

        measure_check = transfer.quality_check_ids.filtered(lambda c: c.point_id == qcp_gsm)
        measure_check.write({'measure': 182.0})
        self.assertEqual(measure_check.measure_success, 'pass')
        measure_check.do_measure()
        self.assertEqual(measure_check.quality_state, 'pass')

        measure_check.do_reset_to_todo()
        measure_check.write({'measure': 195.0})
        self.assertEqual(measure_check.measure_success, 'fail')
        measure_check.do_measure()
        self.assertEqual(measure_check.quality_state, 'fail')

        instr_check = transfer.quality_check_ids.filtered(lambda c: c.point_id == qcp_instr)
        instr_check.do_pass()
        self.assertEqual(instr_check.quality_state, 'pass')

    def test_09_mrp_production_qcp_and_completion_gate(self):
        team = self.env.ref('textile_quality.quality_team_main')
        greige_out = self.env['product.template'].create({
            'name': 'Knitted Single Jersey MO Output',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': self.kg_uom.id,
        }).product_variant_id

        self.env['textile.quality.point'].create({
            'title': 'Manufacturing Greige Fabric Inspection',
            'team_id': team.id,
            'product_ids': [Command.set([greige_out.id])],
            'picking_type_ids': [Command.set([self.warehouse.manu_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'passfail',
            'is_blocking': True,
        })

        mo = self.env['mrp.production'].create({
            'product_id': greige_out.id,
            'product_qty': 25.0,
            'uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })
        mo.action_confirm()
        self.assertEqual(mo.quality_check_count, 1)
        self.assertEqual(mo.quality_check_todo, 1)

        mo.qty_producing = 25.0
        with self.assertRaises(UserError):
            mo.button_mark_done()

        mo.quality_check_ids.do_pass()
        self.assertEqual(mo.quality_check_todo, 0)
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')

    def test_10_qcp_periodic_and_random_frequency(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')

        periodic_qcp = self.env['textile.quality.point'].create({
            'title': 'Periodic Daily Yarn Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.yarn.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'control_frequency': 'periodic',
            'periodic_frequency': 1,
            'periodic_unit': 'day',
            'test_type': 'passfail',
        })

        def _make_receipt():
            pick = self.env['stock.picking'].create({
                'picking_type_id': self.warehouse.in_type_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
                'partner_id': self.supplier.id,
                'move_ids': [Command.create({
                    'product_id': self.yarn.id,
                    'product_uom_qty': 10.0,
                    'uom_id': self.kg_uom.id,
                    'location_id': supplier_loc.id,
                    'location_dest_id': self.warehouse.lot_stock_id.id,
                })],
            })
            pick.action_confirm()
            return pick

        p1 = _make_receipt()
        self.assertEqual(len(p1.quality_check_ids.filtered(lambda c: c.point_id == periodic_qcp)), 1)

        p2 = _make_receipt()
        self.assertEqual(len(p2.quality_check_ids.filtered(lambda c: c.point_id == periodic_qcp)), 0)

        periodic_qcp.last_check_date = fields.Datetime.now() - timedelta(days=2)
        p3 = _make_receipt()
        self.assertEqual(len(p3.quality_check_ids.filtered(lambda c: c.point_id == periodic_qcp)), 1)

        random_qcp = self.env['textile.quality.point'].create({
            'title': 'Random 20% Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.finished_product.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'control_frequency': 'random',
            'random_percentage': 20.0,
            'test_type': 'passfail',
        })
        with patch('odoo.addons.textile_quality.models.quality_point.random.uniform', return_value=50.0):
            p4 = self.env['stock.picking'].create({
                'picking_type_id': self.warehouse.in_type_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
                'move_ids': [Command.create({
                    'product_id': self.finished_product.id,
                    'product_uom_qty': 5.0,
                    'uom_id': self.finished_product.uom_id.id,
                    'location_id': supplier_loc.id,
                    'location_dest_id': self.warehouse.lot_stock_id.id,
                })],
            })
            p4.action_confirm()
            self.assertEqual(len(p4.quality_check_ids.filtered(lambda c: c.point_id == random_qcp)), 0)

        with patch('odoo.addons.textile_quality.models.quality_point.random.uniform', return_value=5.0):
            p5 = self.env['stock.picking'].create({
                'picking_type_id': self.warehouse.in_type_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
                'move_ids': [Command.create({
                    'product_id': self.finished_product.id,
                    'product_uom_qty': 5.0,
                    'uom_id': self.finished_product.uom_id.id,
                    'location_id': supplier_loc.id,
                    'location_dest_id': self.warehouse.lot_stock_id.id,
                })],
            })
            p5.action_confirm()
            self.assertEqual(len(p5.quality_check_ids.filtered(lambda c: c.point_id == random_qcp)), 1)

    def test_11_quality_alerts_and_team_dashboard(self):
        team = self.env.ref('textile_quality.quality_team_main')
        reason = self.env.ref('textile_quality.reason_moisture')

        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 20.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 240.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        receipt.move_ids.write({'quantity': 20.0, 'picked': True})
        receipt.button_validate()
        qc = po.material_qc_ids

        check = self.env['textile.quality.check'].create({
            'title': 'Cone Moisture Check',
            'team_id': team.id,
            'product_id': self.yarn.id,
            'picking_id': receipt.id,
            'material_qc_id': qc.id,
            'reason_id': reason.id,
            'additional_note': 'Moisture 10.1%',
        })
        check.do_fail()
        alert_action = check.action_create_alert()
        alert = self.env['textile.quality.alert'].browse(alert_action['res_id'])
        self.assertEqual(alert.check_id, check)
        self.assertEqual(alert.purchase_id, po)
        self.assertEqual(alert.partner_id, self.supplier)
        self.assertEqual(alert.material_qc_id, qc)
        self.assertEqual(alert.reason_id, reason)
        self.assertGreaterEqual(team.alert_open_count, 1)
        self.assertGreaterEqual(team.check_fail_count, 1)

        alert.action_mark_resolved()
        self.assertTrue(alert.stage_done)
        self.assertTrue(alert.date_close)

        qc_alert_action = qc.action_create_quality_alert()
        qc_alert = self.env['textile.quality.alert'].browse(qc_alert_action['res_id'])
        self.assertEqual(qc_alert.material_qc_id, qc)

    def test_12_qc_centre_enforces_pending_qcp_before_stock_release(self):
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        self.env['textile.quality.point'].create({
            'title': 'Mandatory Yarn Count Check in QC Centre',
            'team_id': lab_team.id,
            'product_ids': [Command.set([self.yarn.id])],
            'picking_type_ids': [Command.set([self.warehouse.material_qc_in_type_id.id])],
            'measure_on': 'product',
            'test_type': 'measure',
            'norm': 40.0,
            'norm_unit': 'Ne',
            'tolerance_min': 39.0,
            'tolerance_max': 41.0,
            'is_blocking': True,
        })

        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 30.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 240.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        self.assertEqual(receipt.quality_check_count, 1)

        # Receiving into Quality Check Centre must not be blocked
        receipt.move_ids.write({'quantity': 30.0, 'picked': True})
        receipt.button_validate()
        qc = po.material_qc_ids
        self.assertEqual(qc.quality_check_count, 1)
        self.assertEqual(qc.quality_check_todo, 1)

        # Releasing passed qty to WH/Stock waits until Measure Check completes
        with self.assertRaises(UserError):
            qc.action_validate_qc()

        measure_check = qc.quality_check_ids
        measure_check.write({'measure': 40.2})
        measure_check.do_measure()
        self.assertEqual(measure_check.quality_state, 'pass')
        self.assertEqual(qc.quality_check_todo, 0)

        qc.action_validate_qc()
        self.assertEqual(qc.state, 'done')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            30.0,
        )
