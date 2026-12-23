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
class TestWeavingIntegrations(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.meter_uom = cls.env.ref('uom.product_uom_meter', raise_if_not_found=False) or cls.kg_uom

        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Weaving Partner',
        })
        cls.fabric = cls.env['product.template'].create({
            'name': 'Test Integration Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id
        cls.yarn = cls.env['product.template'].create({
            'name': 'Test Integration Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Test Integration Loom',
            'company_id': cls.company.id,
        })

    def test_01_mrp_routing_workcenter_company_compute(self):
        routing_no_bom = self.env['mrp.routing.workcenter'].create({
            'name': 'Standalone Weaving Op',
            'workcenter_id': self.workcenter.id,
        })
        self.assertEqual(routing_no_bom.company_id, self.company)

        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.fabric.product_tmpl_id.id,
            'product_qty': 1.0,
            'company_id': self.company.id,
        })
        routing_with_bom = self.env['mrp.routing.workcenter'].create({
            'name': 'BOM Weaving Op',
            'workcenter_id': self.workcenter.id,
            'bom_id': bom.id,
        })
        self.assertEqual(routing_with_bom.company_id, bom.company_id)

    def test_02_sale_order_weaving_planning(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                Command.create({
                    'product_id': self.fabric.id,
                    'product_uom_qty': 120.0,
                    'product_uom_id': self.meter_uom.id,
                    'textile_process_type': 'weaving',
                }),
            ],
        })
        self.assertTrue(order.has_weaving_lines)
        self.assertEqual(order.weaving_planning_count, 0)

        order.action_create_textile_plannings()
        self.assertEqual(order.weaving_planning_count, 1)
        plan = order.order_line.weaving_planning_id
        self.assertTrue(plan)
        self.assertEqual(plan.sale_order_id, order)
        self.assertEqual(plan.planned_length, 120.0)

        action = order.action_view_weaving_plannings()
        self.assertEqual(action['res_model'], 'textile.production.planning')
        self.assertEqual(action['view_mode'], 'form')
        self.assertEqual(action['res_id'], plan.id)

    def test_03_purchase_order_and_picking_mo_creation(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'textile_base.enable_material_requisition', 'False'
        )
        self.env['ir.config_parameter'].sudo().set_param(
            'textile_base.create_mo_on_receipt', 'True'
        )

        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 100.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1200,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 10.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Weaving',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 60.0,
                }),
            ],
        })

        po = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'production_planning_id': plan.id,
            'order_line': [
                Command.create({
                    'product_id': self.yarn.id,
                    'product_qty': 10.0,
                    'product_uom_id': self.kg_uom.id,
                    'price_unit': 5.0,
                }),
            ],
        })
        self.assertEqual(po.production_count, 0)
        self.assertIsNone(po.action_view_production())

        po.button_confirm()
        picking = po.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertTrue(picking)
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()

        self.assertTrue(plan.production_id)
        self.assertEqual(po.production_id, plan.production_id)
        self.assertEqual(po.production_count, 1)

        action = po.action_view_production()
        self.assertEqual(action['res_model'], 'mrp.production')
        self.assertEqual(action['res_id'], plan.production_id.id)
