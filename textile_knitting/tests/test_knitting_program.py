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
class TestKnittingProgram(KnittingTestCommon):

    def test_01_sequence_and_fabric_weight_computation(self):
        prog = self._create_program()
        self.assertNotEqual(prog.name, 'New')
        self.assertEqual(prog.estimated_fabric_weight, 100.0)
        self.assertEqual(prog.total_yarn_qty, 102.0)
        self.assertEqual(prog.yarn_line_ids.net_yarn_qty, 100.0)
        self.assertEqual(prog.remaining_qty, 100.0)

        # Meter UoM with tubular vs open_width fabric form
        prog_tubular = self._create_program(
            planned_qty=100.0,
            uom_id=self.meter_uom.id,
            fabric_form='tubular',
            target_gsm=200.0,
            target_width=30.0,
        )
        expected_tubular = round((100.0 * (30.0 * 0.0254 * 2.0) * 200.0) / 1000.0, 4)
        self.assertAlmostEqual(prog_tubular.estimated_fabric_weight, expected_tubular, places=3)

        prog_open = self._create_program(
            planned_qty=100.0,
            uom_id=self.meter_uom.id,
            fabric_form='open_width',
            target_gsm=200.0,
            target_width=60.0,
        )
        expected_open = round((100.0 * (60.0 * 0.0254 * 1.0) * 200.0) / 1000.0, 4)
        self.assertAlmostEqual(prog_open.estimated_fabric_weight, expected_open, places=3)

        # Piece form with meter UoM cannot derive weight from GSM/width
        prog_piece = self._create_program(
            planned_qty=50.0,
            uom_id=self.meter_uom.id,
            fabric_form='piece',
            target_gsm=200.0,
            target_width=20.0,
        )
        self.assertEqual(prog_piece.estimated_fabric_weight, 0.0)

    def test_02_bom_population_and_wastage_scaling(self):
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.greige_fabric.product_tmpl_id.id,
            'product_id': self.greige_fabric.id,
            'product_qty': 1.0,
            'product_uom_id': self.kg_uom.id,
            'type': 'normal',
            'bom_line_ids': [
                Command.create({
                    'product_id': self.yarn_cotton.id,
                    'product_qty': 0.95,
                    'product_uom_id': self.kg_uom.id,
                }),
                Command.create({
                    'product_id': self.yarn_lycra.id,
                    'product_qty': 0.05,
                    'product_uom_id': self.kg_uom.id,
                }),
            ],
        })
        prog = self._create_program(
            bom_id=bom.id,
            planned_qty=200.0,
            expected_wastage_pct=5.0,
            yarn_line_ids=[],
        )
        prog._populate_yarn_lines_from_bom()
        self.assertEqual(len(prog.yarn_line_ids), 2)
        cotton_line = prog.yarn_line_ids.filtered(lambda line: line.yarn_product_id == self.yarn_cotton)
        lycra_line = prog.yarn_line_ids.filtered(lambda line: line.yarn_product_id == self.yarn_lycra)
        self.assertAlmostEqual(cotton_line.yarn_pct, 95.0, places=2)
        self.assertAlmostEqual(lycra_line.yarn_pct, 5.0, places=2)
        self.assertAlmostEqual(cotton_line.required_qty, 199.5, places=2)
        self.assertAlmostEqual(lycra_line.required_qty, 10.5, places=2)

    def test_03_program_and_line_constraints(self):
        with self.assertRaises(ValidationError):
            self._create_program(planned_qty=0.0)

        with self.assertRaises(ValidationError):
            self._create_program(batch_qty=-5.0)

        with self.assertRaises(ValidationError):
            self._create_program(rpm=-10.0)

        with self.assertRaises(ValidationError):
            self._create_program(target_gsm=-1.0)

        with self.assertRaises(ValidationError):
            self._create_program(target_width=-1.0)

        with self.assertRaises(ValidationError):
            self._create_program(expected_wastage_pct=-1.0)

        with self.assertRaises(ValidationError):
            self._create_program(expected_wastage_pct=100.0)

        with self.assertRaises(ValidationError):
            self._create_program(machine_id=self.non_knitting_wc.id)

        with self.assertRaises(ValidationError):
            self._create_program(knitting_type='weft', machine_id=self.warp_machine.id)

        with self.assertRaises(ValidationError):
            self._create_program(yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 120.0,
                'required_qty': 10.0,
                'uom_id': self.kg_uom.id,
            })])

        with self.assertRaises(ValidationError):
            self._create_program(yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 50.0,
                'required_qty': 0.0,
                'uom_id': self.kg_uom.id,
            })])

        with self.assertRaises(ValidationError):
            self._create_program(yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 50.0,
                'required_qty': 10.0,
                'uom_id': self.meter_uom.id,
            })])

        with self.assertRaises(ValidationError):
            self._create_program(yarn_line_ids=[
                Command.create({
                    'yarn_product_id': self.yarn_cotton.id,
                    'yarn_pct': 60.0,
                    'required_qty': 60.0,
                    'uom_id': self.kg_uom.id,
                }),
                Command.create({
                    'yarn_product_id': self.yarn_lycra.id,
                    'yarn_pct': 50.0,
                    'required_qty': 50.0,
                    'uom_id': self.kg_uom.id,
                }),
            ])

    def test_04_confirm_cancel_reset_lifecycle(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')

        prog_empty = self._create_program(yarn_line_ids=[])
        with self.assertRaises(UserError):
            prog_empty.action_confirm()

        prog = self._create_program()
        prog.action_confirm()
        self.assertEqual(prog.state, 'confirmed')

        prog.action_cancel()
        self.assertEqual(prog.state, 'cancelled')

        prog.action_reset_draft()
        self.assertEqual(prog.state, 'draft')

        # Cannot cancel a done programme
        prog.state = 'done'
        with self.assertRaises(UserError):
            prog.action_cancel()

    def test_05_confirm_requires_requisition_when_enabled(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'True')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')

        prog = self._create_program()
        with self.assertRaises(UserError):
            prog.action_confirm()

        prog.action_create_material_requisition()
        self.assertEqual(prog.requisition_count, 1)
        prog.action_confirm()
        self.assertEqual(prog.state, 'confirmed')

    def test_06_single_and_batch_knitting_order_creation(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')

        prog = self._create_program(planned_qty=100.0)
        with self.assertRaises(UserError):
            prog.action_create_knitting_order()

        prog.action_confirm()
        prog.action_create_knitting_order()
        self.assertEqual(prog.production_count, 1)
        self.assertEqual(prog.remaining_qty, 0.0)

        mo = prog.production_ids
        self.assertEqual(mo.production_type, 'knitting')
        self.assertEqual(mo.knitting_machine_id, self.weft_machine)
        self.assertEqual(mo.operator_id, self.operator)
        self.assertEqual(mo.target_gsm, 180.0)
        self.assertEqual(mo.move_raw_ids.knitting_program_line_id, prog.yarn_line_ids)

        # Cannot cancel programme with active MO
        with self.assertRaises(UserError):
            prog.action_cancel()

        # Cannot create another MO when remaining_qty is 0
        with self.assertRaises(UserError):
            prog.action_create_knitting_order()

        # Enable batch assignment and test multi-machine splitting
        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'True')
        prog_batch = self._create_program(
            planned_qty=180.0,
            batch_qty=100.0,
            yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 100.0,
                'required_qty': 183.6,
                'uom_id': self.kg_uom.id,
            })],
        )
        prog_batch.action_confirm()
        prog_batch.action_create_knitting_order()
        self.assertEqual(prog_batch.production_count, 2)
        self.assertEqual(prog_batch.remaining_qty, 0.0)
        self.assertAlmostEqual(sum(prog_batch.production_ids.mapped('product_qty')), 180.0, places=2)
        self.assertAlmostEqual(
            sum(prog_batch.production_ids.mapped('move_raw_ids.product_uom_qty')),
            183.6,
            places=2,
        )
        machines_used = prog_batch.production_ids.mapped('knitting_machine_id')
        self.assertIn(self.weft_machine, machines_used)
        self.assertIn(self.weft_machine_2, machines_used)

        # Guard against > 200 batches
        prog_tiny = self._create_program(planned_qty=500.0, batch_qty=1.0)
        prog_tiny.action_confirm()
        with self.assertRaises(UserError):
            prog_tiny.action_create_knitting_order()
