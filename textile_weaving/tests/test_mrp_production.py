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
class TestWeavingMrpProduction(TransactionCase):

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
            'name': 'MO Test Greige Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'MO Test Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'MO Test Loom 01',
            'company_id': cls.company.id,
        })
        cls.operator = cls.env['hr.employee'].create({
            'name': 'MO Test Weaving Operator',
            'company_id': cls.company.id,
        })

    def _create_confirmed_mo(self):
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Weaving',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        return plan.production_id

    def test_01_start_requires_operator(self):
        """Starting a Weaving Order without an operator raises UserError."""
        mo = self._create_confirmed_mo()
        with self.assertRaises(UserError):
            mo.action_start()

        mo.weaving_operator_id = self.operator
        mo.action_start()
        self.assertTrue(mo.shift_entry_ids)

    def test_02_mark_done_requires_shift_output(self):
        """Completing a Weaving Order without shift produced quantity raises UserError."""
        mo = self._create_confirmed_mo()
        mo.weaving_operator_id = self.operator
        mo.workorder_ids.button_start()
        mo.workorder_ids.button_finish()
        with self.assertRaises(UserError):
            mo.button_mark_done()

    def test_04_mark_done_requires_all_workorders_done(self):
        """Completing a Weaving Order with unfinished work orders raises UserError."""
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Warping',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Weaving',
                    'sequence': 20,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        mo = plan.production_id
        mo.weaving_operator_id = self.operator

        warping, _weaving = mo.workorder_ids.sorted(key=lambda w: (w.sequence, w.id))
        warping.button_start()
        mo.shift_entry_ids[:1].produced_qty = 100.0
        warping.button_finish()

        with self.assertRaises(UserError):
            mo.button_mark_done()

    def test_05_action_start_defaults_shift_entry_to_first_workorder(self):
        """Starting a Weaving MO creates the default shift entry for the first uncompleted work order."""
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Warping',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Weaving',
                    'sequence': 20,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        mo = plan.production_id
        mo.weaving_operator_id = self.operator

        warping = mo.workorder_ids.sorted(key=lambda w: (w.sequence, w.id))[0]
        mo.action_start()
        self.assertEqual(mo.shift_entry_ids[:1].workorder_id, warping)

    def test_06_total_shift_produced_counts_only_final_workorder(self):
        """Intermediate stages do not inflate total_shift_produced_qty on the Weaving MO."""
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 300.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 30.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Warping',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Sizing',
                    'sequence': 20,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Weaving',
                    'sequence': 30,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        mo = plan.production_id
        warping, sizing, weaving = mo.workorder_ids.sorted(key=lambda w: (w.sequence, w.id))

        ShiftEntry = self.env['textile.weaving.shift.entry']
        for wo, waste in ((warping, 2.0), (sizing, 3.0), (weaving, 5.0)):
            entry = ShiftEntry.create({
                'production_id': mo.id,
                'workorder_id': wo.id,
                'workcenter_id': self.workcenter.id,
                'operator_id': self.operator.id,
                'shift': 'shift_a',
                'produced_qty': 300.0,
                'waste_qty': waste,
            })
            entry.action_confirm()

        self.assertAlmostEqual(mo.total_shift_produced_qty, 300.0)
        self.assertAlmostEqual(mo.total_shift_waste_qty, 10.0)

    def test_03_workorders_must_start_in_sequence(self):
        """Downstream weaving work orders cannot start before earlier ones finish."""
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Warping',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Sizing',
                    'sequence': 20,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 30.0,
                }),
                Command.create({
                    'name': 'Weaving',
                    'sequence': 30,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        mo = plan.production_id
        mo.weaving_operator_id = self.operator

        warping, sizing, weaving = mo.workorder_ids.sorted(key=lambda w: (w.sequence, w.id))

        with self.assertRaises(UserError):
            sizing.button_start()
        with self.assertRaises(UserError):
            weaving.button_start()

        warping.button_start()
        self.assertEqual(warping.state, 'progress')
        with self.assertRaises(UserError):
            sizing.button_start()

        warping.button_finish()
        self.assertEqual(warping.state, 'done')

        sizing.button_start()
        self.assertEqual(sizing.state, 'progress')
        sizing.button_finish()

        weaving.button_start()
        self.assertEqual(weaving.state, 'progress')
