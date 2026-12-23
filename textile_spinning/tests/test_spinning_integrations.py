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
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSpinningIntegrations(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Spinning Partner',
        })
        cls.yarn = cls.env['product.template'].create({
            'name': 'Test Integration Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.raw_fiber = cls.env['product.template'].create({
            'name': 'Test Integration Raw Fiber',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

    def test_01_mrp_workcenter_spinning_stage(self):
        workcenter = self.env['mrp.workcenter'].create({
            'name': 'Test Carding Machine 01',
            'spinning_stage': 'carding',
            'company_id': self.company.id,
        })
        self.assertEqual(workcenter.spinning_stage, 'carding')

    def test_02_sale_order_spinning_planning(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                Command.create({
                    'product_id': self.yarn.id,
                    'product_uom_qty': 150.0,
                    'product_uom_id': self.kg_uom.id,
                    'textile_process_type': 'spinning',
                }),
            ],
        })
        self.assertTrue(order.has_spinning_lines)
        self.assertEqual(order.spinning_plan_count, 0)

        order.action_create_textile_plannings()
        self.assertEqual(order.spinning_plan_count, 1)
        plan = order.order_line.spinning_plan_id
        self.assertTrue(plan)
        self.assertEqual(plan.sale_order_id, order)
        self.assertEqual(plan.planned_qty, 150.0)

        action = order.action_view_spinning_plans()
        self.assertEqual(action['res_model'], 'textile.spinning.plan')
        self.assertEqual(action['view_mode'], 'form')
        self.assertEqual(action['res_id'], plan.id)

    def test_03_purchase_order_and_picking_mo_creation(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'True')

        workcenter = self.env['mrp.workcenter'].create({
            'name': 'Test Ring Frame Integration',
            'spinning_stage': 'ring_spinning',
            'company_id': self.company.id,
        })
        plan = self.env['textile.spinning.plan'].create({
            'yarn_id': self.yarn.id,
            'yarn_count': 30.0,
            'yarn_count_unit': 'ne',
            'planned_qty': 85.0,
            'uom_id': self.kg_uom.id,
            'realization_percent': 85.0,
            'mixing_line_ids': [
                Command.create({
                    'fiber_id': self.raw_fiber.id,
                    'blend_percent': 100.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'stage': 'ring_spinning',
                    'name': 'Ring Spinning',
                    'sequence': 10,
                    'workcenter_id': workcenter.id,
                    'duration_expected': 60.0,
                }),
            ],
        })

        po = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'spinning_plan_id': plan.id,
            'order_line': [
                Command.create({
                    'product_id': self.raw_fiber.id,
                    'product_qty': 100.0,
                    'product_uom_id': self.kg_uom.id,
                    'price_unit': 4.0,
                }),
            ],
        })
        self.assertEqual(po.spinning_production_count, 0)
        self.assertIsNone(po.action_view_spinning_production())

        po.button_confirm()
        picking = po.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertTrue(picking)
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()

        self.assertTrue(plan.production_id)
        self.assertEqual(po.spinning_production_id, plan.production_id)
        self.assertEqual(po.spinning_production_count, 1)

        action = po.action_view_spinning_production()
        self.assertEqual(action['res_model'], 'mrp.production')
        self.assertEqual(action['res_id'], plan.production_id.id)
