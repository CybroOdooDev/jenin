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
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestWeavingProductionPlanning(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env['ir.config_parameter'].sudo().set_param(
            'textile_base.enable_material_requisition', 'False'
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'textile_base.create_mo_on_receipt', 'False'
        )

        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.meter_uom = cls.env.ref('uom.product_uom_meter', raise_if_not_found=False) or cls.kg_uom

        cls.fabric = cls.env['product.template'].create({
            'name': 'Test Greige Cotton Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.warp_yarn = cls.env['product.template'].create({
            'name': 'Test 40s Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Test Airjet Loom 01',
            'company_id': cls.company.id,
        })

    def _create_plan(self, planned_length=500.0):
        return self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': planned_length,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.warp_yarn.id,
                    'ends': 2400,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 45.0,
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

    def test_01_planning_creation_and_validation(self):
        """Weaving Planning computes totals and rejects invalid length or missing lines."""
        plan = self._create_plan(planned_length=500.0)
        self.assertNotEqual(plan.name, 'New')
        self.assertEqual(plan.state, 'draft')
        self.assertEqual(plan.total_ends, 2400)
        self.assertAlmostEqual(plan.total_warp_qty, 45.0)

        invalid_len = self._create_plan(planned_length=0.0)
        with self.assertRaises(UserError):
            invalid_len.action_confirm()

        no_lines = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 100.0,
            'planned_length_uom_id': self.meter_uom.id,
        })
        with self.assertRaises(UserError):
            no_lines.action_confirm()

    def test_02_confirm_creates_weaving_order(self):
        """Confirming a Weaving Planning record generates a linked Weaving Order."""
        plan = self._create_plan(planned_length=400.0)
        plan.action_confirm()

        self.assertEqual(plan.state, 'confirmed')
        self.assertTrue(plan.production_id)
        self.assertEqual(plan.production_id.production_planning_id, plan)
        self.assertAlmostEqual(plan.production_id.product_qty, 400.0)
        self.assertTrue(plan.production_id.workorder_ids)

    def test_03_done_requires_completed_order(self):
        """Marking a Weaving Planning record done fails while its Weaving Order is still open."""
        plan = self._create_plan(planned_length=250.0)
        plan.action_confirm()

        with self.assertRaises(UserError):
            plan.action_done()
