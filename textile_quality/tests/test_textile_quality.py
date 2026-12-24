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
#    This program is distributed in the hope that it will be useful,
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
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTextileQuality(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)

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

    def test_01_no_quarantine_model_and_direct_po_receipt_routing(self):
        self.assertNotIn('textile.material.qc', self.env)
        for removed in ('material_qc_location_id', 'material_qc_in_type_id', 'material_qc_transfer_type_id'):
            self.assertNotIn(removed, self.warehouse._fields)

        po_material = self.env['purchase.order'].with_context(default_is_material_po=True).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 40.0,
                'product_uom_id': self.kg_uom.id,
                'price_unit': 240.0,
            })],
        })
        self.assertEqual(po_material.picking_type_id, self.warehouse.in_type_id)
        po_material.button_confirm()
        self.assertEqual(po_material.picking_ids.location_dest_id, self.warehouse.lot_stock_id)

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

        reg_receipt.move_ids.quantity = 10.0
        reg_receipt.move_ids.picked = True
        reg_receipt.button_validate()
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.finished_product, self.warehouse.lot_stock_id),
            10.0,
        )

    def test_02_po_receipt_qcp_blocks_before_stock_and_manual_return(self):
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        self.env['textile.quality.point'].create({
            'title': 'Mandatory Yarn Count Check on Receipt',
            'team_id': lab_team.id,
            'product_ids': [Command.set([self.yarn.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'product',
            'test_type': 'measure',
            'norm': 40.0,
            'norm_unit': 'Ne',
            'tolerance_min': 39.0,
            'tolerance_max': 41.0,
        })

        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'transporter_id': self.transporter.id,
            'order_line': [Command.create({
                'product_id': self.yarn.id,
                'product_qty': 100.0,
                'product_uom_id': self.kg_uom.id,
                'price_unit': 250.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        self.assertEqual(receipt.location_dest_id, self.warehouse.lot_stock_id)
        self.assertEqual(receipt.quality_check_count, 1)
        self.assertEqual(receipt.quality_check_todo, 1)

        receipt.move_ids.write({'quantity': 100.0, 'picked': True})
        with self.assertRaises(UserError):
            receipt.button_validate()

        measure_check = receipt.quality_check_ids
        measure_check.write({'measure': 43.0})
        measure_check.do_measure()
        self.assertEqual(measure_check.quality_state, 'fail')
        self.assertEqual(receipt.quality_check_todo, 0)
        self.assertEqual(receipt.quality_check_fail, 1)

        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(po.order_line.qty_received, 100.0)

        ret_action = receipt.action_return()
        ret_picking = self.env['stock.picking'].browse(ret_action['res_id'])
        ret_picking.move_ids.write({'product_uom_qty': 35.0, 'quantity': 35.0, 'picked': True})
        ret_picking.button_validate()
        self.assertEqual(ret_picking.state, 'done')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            65.0,
        )
        self.assertEqual(po.order_line.qty_received, 65.0)

    def test_03_lot_tracked_po_move_line_checks_and_return(self):
        team = self.env.ref('textile_quality.quality_team_main')
        self.env['textile.quality.point'].create({
            'title': 'Per-Lot Fabric Receipt Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.lot_fabric.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'move_line',
            'test_type': 'passfail',
        })

        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.lot_fabric.id,
                'product_qty': 60.0,
                'product_uom_id': self.kg_uom.id,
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
                'product_uom_id': self.kg_uom.id,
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
                'product_uom_id': self.kg_uom.id,
                'location_id': receipt.location_id.id,
                'location_dest_id': receipt.location_dest_id.id,
                'lot_name': 'LOT-FAIL-02',
                'quantity': 20.0,
                'picked': True,
                'company_id': self.company.id,
            },
        ])
        with self.assertRaises(UserError):
            receipt.button_validate()

        receipt.action_open_quality_check()
        checks = receipt.quality_check_ids
        self.assertEqual(len(checks), 2)
        pass_check = checks.filtered(lambda c: (c.lot_ids[:1].name or c.lot_name) == 'LOT-PASS-01')
        fail_check = checks.filtered(lambda c: (c.lot_ids[:1].name or c.lot_name) == 'LOT-FAIL-02')
        self.assertEqual(len(pass_check), 1)
        self.assertEqual(len(fail_check), 1)
        pass_check.do_pass()
        fail_check.do_fail()

        receipt.button_validate()
        self.assertEqual(pass_check.lot_ids[:1].name, 'LOT-PASS-01')
        self.assertEqual(fail_check.lot_ids[:1].name, 'LOT-FAIL-02')
        self.assertEqual(receipt.quality_check_pass, 1)
        self.assertEqual(receipt.quality_check_fail, 1)

        ret_action = receipt.action_return()
        ret_picking = self.env['stock.picking'].browse(ret_action['res_id'])
        fail_lot = self.env['stock.lot'].search([
            ('name', '=', 'LOT-FAIL-02'),
            ('product_id', '=', self.lot_fabric.id),
        ], limit=1)
        ret_move = ret_picking.move_ids
        ret_move.product_uom_qty = 20.0
        ret_move.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': ret_move.id,
            'picking_id': ret_picking.id,
            'product_id': self.lot_fabric.id,
            'product_uom_id': self.kg_uom.id,
            'location_id': ret_picking.location_id.id,
            'location_dest_id': ret_picking.location_dest_id.id,
            'lot_id': fail_lot.id,
            'quantity': 20.0,
            'picked': True,
            'company_id': self.company.id,
        })
        ret_picking.button_validate()

        pass_lot = self.env['stock.lot'].search([
            ('name', '=', 'LOT-PASS-01'),
            ('product_id', '=', self.lot_fabric.id),
        ], limit=1)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.lot_fabric, self.warehouse.lot_stock_id, lot_id=pass_lot,
            ),
            40.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.lot_fabric, self.warehouse.lot_stock_id, lot_id=fail_lot,
            ),
            0.0,
        )
        self.assertEqual(po.order_line.qty_received, 40.0)

    def test_04_non_admin_inspector_and_manager_approval(self):
        team = self.env.ref('textile_quality.quality_team_main')
        self.env['textile.quality.point'].create({
            'title': 'Inspector Pass/Fail Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.yarn.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'passfail',
        })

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
            'name': 'Textile Purchase & QC Manager',
            'login': 'textile_manager_qc_test',
            'email': 'manager_qc@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_manager').id,
                self.env.ref('stock.group_stock_user').id,
                self.env.ref('textile_quality.group_textile_qc_manager').id,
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
                'product_uom_id': self.kg_uom.id,
                'price_unit': 200.0,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'to approve')

        po.with_user(manager).button_approve()
        self.assertEqual(po.state, 'purchase')
        receipt = po.picking_ids
        self.assertEqual(receipt.location_dest_id, self.warehouse.lot_stock_id)
        self.assertEqual(receipt.quality_check_todo, 1)

        receipt.with_user(inspector).quality_check_ids.do_pass()
        receipt.with_user(inspector).move_ids.write({'quantity': 50.0, 'picked': True})
        receipt.with_user(inspector).button_validate()

        self.assertEqual(receipt.state, 'done')
        self.assertEqual(receipt.quality_check_ids.user_id, inspector)
        receipt.quality_check_ids.with_user(manager).do_reset_to_todo()
        self.assertEqual(receipt.quality_check_ids.quality_state, 'none')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.yarn, self.warehouse.lot_stock_id),
            50.0,
        )

    def test_05_demo_loaders_idempotent(self):
        if not self.env.ref('textile_base.demo_material_yarn', raise_if_not_found=False):
            self.skipTest('Demo master materials are not loaded.')
        PurchaseOrder = self.env['purchase.order']
        QualityPoint = self.env['textile.quality.point']

        PurchaseOrder._load_textile_purchase_demo()
        QualityPoint._load_demo_data()
        QualityPoint._load_demo_data()

        qcp_fabric = self.env.ref('textile_quality.demo_qcp_fabric_gsm')
        qcp_knitting = self.env.ref('textile_quality.demo_qcp_knitting_gsm')
        qc_yarn = self.env.ref('textile_quality.demo_qc_yarn_moisture')
        qc_fabric = self.env.ref('textile_quality.demo_qc_fabric_gsm')
        alert = self.env.ref('textile_quality.demo_alert_shade')

        self.assertEqual(qcp_fabric.picking_type_ids, self.warehouse.in_type_id)
        self.assertEqual(qcp_knitting.picking_type_ids, self.warehouse.manu_type_id)
        self.assertEqual(qc_yarn.quality_state, 'fail')
        self.assertEqual(qc_fabric.quality_state, 'pass')
        self.assertEqual(alert.check_id, qc_yarn)

    def test_06_internal_transfer_qcp_blocks_until_pass(self):
        team = self.env.ref('textile_quality.quality_team_main')
        self.env['textile.quality.point'].create({
            'title': 'Internal Issue Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.finished_product.id])],
            'picking_type_ids': [Command.set([self.warehouse.int_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'passfail',
        })
        shelf = self.env['stock.location'].create({
            'name': 'Production Floor',
            'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id,
            'company_id': self.company.id,
        })
        self.env['stock.quant']._update_available_quantity(
            self.finished_product,
            self.warehouse.lot_stock_id,
            15.0,
        )
        internal = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.int_type_id.id,
            'location_id': self.warehouse.lot_stock_id.id,
            'location_dest_id': shelf.id,
            'move_ids': [Command.create({
                'product_id': self.finished_product.id,
                'product_uom_qty': 10.0,
                'product_uom': self.finished_product.uom_id.id,
                'location_id': self.warehouse.lot_stock_id.id,
                'location_dest_id': shelf.id,
            })],
        })
        internal.action_confirm()
        self.assertEqual(internal.quality_check_todo, 1)
        internal.move_ids.write({'quantity': 10.0, 'picked': True})
        with self.assertRaises(UserError):
            internal.button_validate()

        internal.quality_check_ids.do_pass()
        internal.button_validate()
        self.assertEqual(internal.state, 'done')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(self.finished_product, shelf),
            10.0,
        )

    def test_07_qcp_passfail_measure_and_blocking_transfer(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')

        self.env['textile.quality.point'].create([
            {
                'title': 'Visual Cone Inspection',
                'team_id': team.id,
                'user_id': self.env.user.id,
                'product_ids': [Command.set([self.finished_product.id])],
                'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
                'measure_on': 'operation',
                'test_type': 'passfail',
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
                'product_uom': self.finished_product.uom_id.id,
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
        self.assertEqual(passfail_check.user_id, self.env.user)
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
                'product_uom': self.kg_uom.id,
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
        })

        mo = self.env['mrp.production'].create({
            'product_id': greige_out.id,
            'product_qty': 25.0,
            'product_uom_id': self.kg_uom.id,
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
                    'product_uom': self.kg_uom.id,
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

        p1.quality_check_ids.filtered(lambda c: c.point_id == periodic_qcp).write({
            'control_date': fields.Datetime.now() - timedelta(days=2),
        })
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
                    'product_uom': self.finished_product.uom_id.id,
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
                    'product_uom': self.finished_product.uom_id.id,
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
                'product_uom_id': self.kg_uom.id,
                'price_unit': 240.0,
            })],
        })
        po.button_confirm()
        receipt = po.picking_ids
        receipt.move_ids.write({'quantity': 20.0, 'picked': True})
        receipt.button_validate()

        check = self.env['textile.quality.check'].create({
            'title': 'Cone Moisture Check',
            'team_id': team.id,
            'product_id': self.yarn.id,
            'picking_id': receipt.id,
            'additional_note': 'Moisture 10.1%',
        })
        check.do_fail()
        alert_action = check.action_create_alert()
        alert = self.env['textile.quality.alert'].browse(alert_action['res_id'])
        alert.reason_id = reason
        self.assertEqual(alert.check_id, check)
        self.assertEqual(alert.partner_id, self.supplier)
        self.assertEqual(alert.reason_id, reason)
        self.assertGreaterEqual(team.alert_open_count, 1)
        self.assertGreaterEqual(team.check_fail_count, 1)

        alert.action_mark_resolved()
        self.assertTrue(alert.stage_done)
        self.assertTrue(alert.date_close)

        pick_alert_action = receipt.action_create_quality_alert()
        pick_alert = self.env['textile.quality.alert'].browse(pick_alert_action['res_id'])
        self.assertEqual(pick_alert.picking_id, receipt)
        self.assertEqual(pick_alert.purchase_id, po)

    def test_12_qcp_enterprise_apply_on_category_responsible_and_notes(self):
        point_fields = self.env['textile.quality.point']._fields
        for removed in ('material_type', 'is_blocking', 'reason_id', 'last_check_date'):
            self.assertNotIn(removed, point_fields)
        for added in ('apply_on', 'user_id', 'notes'):
            self.assertIn(added, point_fields)

        check_fields = self.env['textile.quality.check']._fields
        for removed in (
            'material_type', 'is_blocking', 'reason_id', 'tag_ids',
            'purchase_id', 'picking_type_id', 'move_id', 'norm', 'product_tmpl_id',
        ):
            self.assertNotIn(removed, check_fields)
        for added in (
            'lot_ids', 'lot_line_id', 'measure_on', 'qty_to_test', 'qty_line',
            'qty_passed', 'qty_failed', 'uom_id', 'quality_rate',
            'failure_location_id', 'warning_message', 'product_tracking',
            'show_lot_text', 'allowed_product_ids', 'hide_picking_id', 'hide_production_id',
        ):
            self.assertIn(added, check_fields)

        parent_categ = self.env['product.category'].create({'name': 'Textile Fabrics'})
        child_categ = self.env['product.category'].create({
            'name': 'Woven Suiting',
            'parent_id': parent_categ.id,
        })
        suiting = self.env['product.template'].create({
            'name': 'Wool Blend Suiting',
            'categ_id': child_categ.id,
            'type': 'consu',
            'is_storable': True,
            'uom_id': self.kg_uom.id,
        }).product_variant_id

        team = self.env.ref('textile_quality.quality_team_main')
        qcp = self.env['textile.quality.point'].create({
            'title': 'Category Fabric Check',
            'apply_on': 'category',
            'product_category_ids': [Command.set([parent_categ.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'team_id': team.id,
            'user_id': self.env.user.id,
            'measure_on': 'product',
            'test_type': 'passfail',
            'notes': 'Internal QC SOP reference note.',
        })
        self.assertEqual(qcp.notes, 'Internal QC SOP reference note.')

        qcp.apply_on = 'product'
        qcp._onchange_apply_on()
        self.assertFalse(qcp.product_category_ids)
        qcp.write({
            'apply_on': 'category',
            'product_category_ids': [Command.set([parent_categ.id])],
        })

        supplier_loc = self.env.ref('stock.stock_location_suppliers')
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'partner_id': self.supplier.id,
            'move_ids': [Command.create({
                'product_id': suiting.id,
                'product_uom_qty': 12.0,
                'product_uom': self.kg_uom.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        checks = picking.quality_check_ids.filtered(lambda c: c.point_id == qcp)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks.user_id, self.env.user)

    def test_13_manual_measure_check_needs_tolerance_range(self):
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        check = self.env['textile.quality.check'].create({
            'title': 'Manual Dyed Poplin GSM',
            'product_id': self.lot_fabric.id,
            'team_id': lab_team.id,
            'test_type': 'measure',
            'measure': 120.0,
        })
        self.assertFalse(check.point_id)
        self.assertEqual((check.tolerance_min, check.tolerance_max), (0.0, 0.0))
        self.assertEqual(check.measure_success, 'none')
        with self.assertRaises(UserError):
            check.do_measure()
        self.assertEqual(check.quality_state, 'none')

        with self.assertRaises(ValidationError):
            check.write({'tolerance_min': 125.0, 'tolerance_max': 115.0})

        check.write({'tolerance_min': 115.0, 'tolerance_max': 125.0})
        self.assertEqual(check.measure_success, 'pass')
        check.do_measure()
        self.assertEqual(check.quality_state, 'pass')

        qcp = self.env['textile.quality.point'].create({
            'title': 'Zero Holes Allowed',
            'team_id': lab_team.id,
            'test_type': 'measure',
            'tolerance_min': 0.0,
            'tolerance_max': 0.0,
        })
        zero_check = self.env['textile.quality.check'].create({
            'product_id': self.lot_fabric.id,
            'team_id': lab_team.id,
            'point_id': qcp.id,
            'test_type': 'measure',
        })
        zero_check.do_measure()
        self.assertEqual(zero_check.quality_state, 'pass')

        qcp.write({'tolerance_min': 1.0, 'tolerance_max': 2.0})
        self.assertEqual((zero_check.tolerance_min, zero_check.tolerance_max), (0.0, 0.0))

    def test_14_picture_check_needs_picture_to_pass_or_fail(self):
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        pass_check, fail_check = self.env['textile.quality.check'].create([{
            'title': title,
            'product_id': self.lot_fabric.id,
            'team_id': lab_team.id,
            'test_type': 'picture',
        } for title in ('Roll Face Photo', 'Selvedge Photo')])

        with self.assertRaises(UserError):
            pass_check.do_pass()
        with self.assertRaises(UserError):
            fail_check.do_fail()
        self.assertEqual((pass_check | fail_check).mapped('quality_state'), ['none', 'none'])

        picture = (
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
        )
        (pass_check | fail_check).write({'picture': picture})
        pass_check.do_pass()
        fail_check.do_fail()
        self.assertEqual(pass_check.quality_state, 'pass')
        self.assertEqual(fail_check.quality_state, 'fail')

    def test_15_random_point_rolled_once_per_transfer(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')
        random_qcp = self.env['textile.quality.point'].create({
            'title': 'Random 20% Receipt Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.finished_product.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'control_frequency': 'random',
            'random_percentage': 20.0,
            'test_type': 'passfail',
        })
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'move_ids': [Command.create({
                'product_id': self.finished_product.id,
                'product_uom_qty': 5.0,
                'product_uom': self.finished_product.uom_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        uniform = 'odoo.addons.textile_quality.models.quality_point.random.uniform'
        with patch(uniform, return_value=50.0) as roll:
            receipt.action_confirm()
        self.assertEqual(roll.call_count, 1)
        self.assertEqual(receipt.quality_random_point_ids, random_qcp)
        self.assertFalse(receipt.quality_check_ids)

        with patch(uniform, return_value=5.0) as roll:
            receipt._create_quality_checks()
            receipt.move_ids.write({'quantity': 5.0, 'picked': True})
            receipt.button_validate()
        self.assertEqual(roll.call_count, 0)
        self.assertFalse(receipt.quality_check_ids)
        self.assertEqual(receipt.state, 'done')

        copy = receipt.copy()
        self.assertFalse(copy.quality_random_point_ids)
        with patch(uniform, return_value=5.0) as roll:
            copy.action_confirm()
            copy._create_quality_checks()
        self.assertEqual(roll.call_count, 1)
        self.assertEqual(len(copy.quality_check_ids.filtered(lambda c: c.point_id == random_qcp)), 1)

    def test_16_partial_receipt_moves_pending_checks_to_backorder(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')
        qcp = self.env['textile.quality.point'].create({
            'title': 'Per Product Receipt Inspection',
            'team_id': team.id,
            'product_ids': [Command.set([self.yarn.id, self.finished_product.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'product',
            'test_type': 'passfail',
        })

        def _receipt():
            receipt = self.env['stock.picking'].create({
                'picking_type_id': self.warehouse.in_type_id.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
                'move_ids': [Command.create({
                    'product_id': product.id,
                    'product_uom_qty': 10.0,
                    'product_uom': product.uom_id.id,
                    'location_id': supplier_loc.id,
                    'location_dest_id': self.warehouse.lot_stock_id.id,
                }) for product in (self.yarn, self.finished_product)],
            })
            receipt.action_confirm()
            checks = receipt.quality_check_ids.filtered(lambda c: c.point_id == qcp)
            self.assertEqual(len(checks), 2)
            yarn_check = checks.filtered(lambda c: c.product_id == self.yarn)
            other_check = checks - yarn_check
            yarn_check.do_pass()
            yarn_move = receipt.move_ids.filtered(lambda m: m.product_id == self.yarn)
            other_move = receipt.move_ids - yarn_move
            yarn_move.write({'quantity': 10.0, 'picked': True})
            other_move.write({'quantity': 0.0, 'picked': False})
            return receipt, other_check

        receipt, other_check = _receipt()
        wizard = Form.from_action(self.env, receipt.button_validate()).save()
        wizard.process()
        self.assertEqual(receipt.state, 'done')
        backorder = receipt.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(other_check.picking_id, backorder)
        self.assertEqual(other_check.quality_state, 'none')
        self.assertEqual(backorder.quality_check_ids.filtered(lambda c: c.point_id == qcp), other_check)
        backorder.move_ids.write({'quantity': 10.0, 'picked': True})
        with self.assertRaises(UserError):
            backorder.button_validate()
        other_check.do_pass()
        backorder.button_validate()
        self.assertEqual(backorder.state, 'done')

        receipt, other_check = _receipt()
        wizard = Form.from_action(self.env, receipt.button_validate()).save()
        wizard.process_cancel_backorder()
        self.assertEqual(receipt.state, 'done')
        self.assertFalse(other_check.exists())

    def test_17_only_quality_roles_decide_checks(self):
        team = self.env.ref('textile_quality.quality_team_main')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')
        self.env['textile.quality.point'].create({
            'title': 'Receipt Inspection',
            'team_id': team.id,
            'product_ids': [Command.set([self.yarn.id])],
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'passfail',
        })
        warehouse_user = new_test_user(
            self.env, login='qc_warehouse_user', groups='base.group_user,stock.group_stock_user',
        )
        inspector = new_test_user(
            self.env, login='qc_inspector_user', groups='base.group_user,textile_quality.group_textile_qc_inspector',
        )
        manager = new_test_user(
            self.env, login='qc_manager_user', groups='base.group_user,textile_quality.group_textile_qc_manager',
        )

        receipt = self.env['stock.picking'].with_user(warehouse_user).create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'move_ids': [Command.create({
                'product_id': self.yarn.id,
                'product_uom_qty': 5.0,
                'product_uom': self.kg_uom.id,
                'location_id': supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        receipt.action_confirm()
        check = receipt.quality_check_ids
        self.assertEqual(len(check), 1)

        as_warehouse = check.with_user(warehouse_user)
        self.assertEqual(as_warehouse.quality_state, 'none')
        for decide in (as_warehouse.do_pass, as_warehouse.do_fail):
            with self.assertRaises(AccessError):
                decide()
        with self.assertRaises(AccessError):
            as_warehouse.write({'quality_state': 'pass'})
        with self.assertRaises(AccessError):
            as_warehouse.unlink()
        with self.assertRaises(AccessError):
            self.env['textile.quality.check'].with_user(warehouse_user).create({
                'product_id': self.yarn.id,
                'team_id': team.id,
            })

        check.with_user(inspector).do_pass()
        self.assertEqual(check.quality_state, 'pass')
        with self.assertRaises(AccessError):
            check.with_user(inspector).do_reset_to_todo()
        with self.assertRaises(AccessError):
            check.with_user(inspector).unlink()

        receipt.move_ids.write({'quantity': 5.0, 'picked': True})
        receipt.with_user(warehouse_user).button_validate()
        self.assertEqual(receipt.state, 'done')

        check.with_user(manager).do_reset_to_todo()
        self.assertEqual(check.quality_state, 'none')
        check.with_user(manager).unlink()
        self.assertFalse(check.exists())
