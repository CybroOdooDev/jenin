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
class TestSpinningPlan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')

        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.yarn = cls.env['product.template'].create({
            'name': 'Test 30s Carded Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.raw_fiber = cls.env['product.template'].create({
            'name': 'Test Raw Cotton Fiber',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Test Ring Frame 01',
            'spinning_stage': 'ring_spinning',
            'company_id': cls.company.id,
        })

    def _create_plan(self, planned_qty=200.0):
        return self.env['textile.spinning.plan'].create({
            'yarn_id': self.yarn.id,
            'yarn_count': 30.0,
            'yarn_count_unit': 'ne',
            'planned_qty': planned_qty,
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
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 60.0,
                }),
            ],
        })

    def test_01_spinning_plan_creation_and_validation(self):
        """Spinning Planning computes blend totals and rejects invalid qty or missing lines."""
        plan = self._create_plan(planned_qty=200.0)
        self.assertNotEqual(plan.name, 'New')
        self.assertEqual(plan.state, 'draft')
        self.assertAlmostEqual(plan.total_blend_percent, 100.0)
        self.assertGreater(plan.mixing_line_ids.required_quantity, 200.0)

        invalid_qty = self._create_plan(planned_qty=0.0)
        with self.assertRaises(UserError):
            invalid_qty.action_confirm()

        no_mixing = self.env['textile.spinning.plan'].create({
            'yarn_id': self.yarn.id,
            'planned_qty': 100.0,
            'uom_id': self.kg_uom.id,
        })
        with self.assertRaises(UserError):
            no_mixing.action_confirm()

    def test_02_confirm_creates_spinning_order(self):
        """Confirming a Spinning Planning record generates a linked Spinning Order."""
        plan = self._create_plan(planned_qty=150.0)
        plan.action_confirm()

        self.assertEqual(plan.state, 'confirmed')
        self.assertTrue(plan.production_id)
        self.assertEqual(plan.production_id.spinning_plan_id, plan)
        self.assertAlmostEqual(plan.production_id.product_qty, 150.0)
        self.assertTrue(plan.production_id.workorder_ids)

    def test_03_done_requires_completed_order(self):
        """Marking a Spinning Planning record done fails while its Spinning Order is still open."""
        plan = self._create_plan(planned_qty=120.0)
        plan.action_confirm()

        with self.assertRaises(UserError):
            plan.action_done()
