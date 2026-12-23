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
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .common import KnittingTestCommon


@tagged('post_install', '-at_install')
class TestKnittingProduction(KnittingTestCommon):

    def _create_confirmed_program_and_mo(self, preferred_lot=None):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')
        prog = self._create_program(
            yarn_line_ids=[Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 100.0,
                'required_qty': 102.0,
                'uom_id': self.kg_uom.id,
                'preferred_lot_id': preferred_lot.id if preferred_lot else False,
            })],
        )
        prog.action_confirm()
        prog.action_create_knitting_order()
        return prog, prog.production_ids

    def test_01_mrp_production_constraints(self):
        with self.assertRaises(ValidationError):
            self.env['mrp.production'].create({
                'product_id': self.greige_fabric.id,
                'product_qty': 50.0,
                'product_uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'knitting_type': 'weft',
                'knitting_machine_id': self.non_knitting_wc.id,
            })

        with self.assertRaises(ValidationError):
            self.env['mrp.production'].create({
                'product_id': self.greige_fabric.id,
                'product_qty': 50.0,
                'product_uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'knitting_type': 'weft',
                'knitting_machine_id': self.warp_machine.id,
            })

        with self.assertRaises(ValidationError):
            self.env['mrp.production'].create({
                'product_id': self.greige_fabric.id,
                'product_qty': 50.0,
                'product_uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'rpm': -5.0,
            })

        with self.assertRaises(ValidationError):
            self.env['mrp.production'].create({
                'product_id': self.greige_fabric.id,
                'product_qty': 50.0,
                'product_uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'expected_wastage_pct': 100.0,
            })

    def test_02_start_knitting_requires_machine_and_operator(self):
        _prog, mo = self._create_confirmed_program_and_mo()
        mo.knitting_machine_id = False
        with self.assertRaises(UserError):
            mo.action_start_knitting()

        mo.knitting_machine_id = self.weft_machine
        mo.operator_id = False
        with self.assertRaises(UserError):
            mo.action_start_knitting()

    def test_03_start_knitting_preferred_lot_and_mark_done(self):
        lot_other = self.env['stock.lot'].create({
            'name': 'LOT-OLD',
            'product_id': self.yarn_cotton.id,
        })
        lot_pref = self.env['stock.lot'].create({
            'name': 'LOT-PREF',
            'product_id': self.yarn_cotton.id,
        })
        self._add_stock(self.yarn_cotton, 200.0, lot=lot_other)
        self._add_stock(self.yarn_cotton, 200.0, lot=lot_pref)

        prog, mo = self._create_confirmed_program_and_mo(preferred_lot=lot_pref)
        mo.action_start_knitting()

        self.assertEqual(mo.state, 'progress')
        self.assertEqual(prog.state, 'in_progress')
        self.assertEqual(len(mo.production_log_ids), 1)
        self.assertEqual(mo.production_log_ids.state, 'running')
        self.assertEqual(mo.move_raw_ids.move_line_ids.lot_id, lot_pref)

        # Cannot mark done with an empty log (0 produced & 0 waste)
        with self.assertRaises(UserError):
            mo.button_mark_done()

        # Cannot mark done with an open machine break
        log = mo.production_log_ids
        log.write({
            'start_time': fields.Datetime.now() - timedelta(minutes=30),
            'produced_qty': 100.0,
            'waste_qty': 2.0,
        })
        brk = self.env['knitting.machine.break'].create({
            'production_id': mo.id,
            'reason_id': self.break_reason.id,
            'start_time': fields.Datetime.now() - timedelta(minutes=15),
        })
        self.assertEqual(brk.machine_id, self.weft_machine)
        self.assertEqual(brk.operator_id, self.operator)
        with self.assertRaises(UserError):
            mo.button_mark_done()

        # Close break and verify metrics + completion
        brk.end_time = brk.start_time + timedelta(minutes=15)
        self.assertAlmostEqual(brk.duration_minutes, 15.0, places=2)
        self.assertEqual(mo.break_count, 1)
        self.assertAlmostEqual(mo.total_break_minutes, 15.0, places=2)
        self.assertAlmostEqual(mo.total_logged_qty, 100.0, places=2)
        self.assertAlmostEqual(mo.total_waste_qty, 2.0, places=2)
        expected_loss = 2.0 / 102.0 * 100.0
        self.assertAlmostEqual(mo.process_loss_pct, expected_loss, places=2)

        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')
        self.assertEqual(log.state, 'done')
        self.assertEqual(prog.state, 'done')
        self.assertAlmostEqual(prog.produced_qty, 100.0, places=2)

    def test_04_button_mark_done_requires_log(self):
        _prog, mo = self._create_confirmed_program_and_mo()
        mo.action_confirm()
        with self.assertRaises(UserError):
            mo.button_mark_done()

    def test_05_production_log_lifecycle_and_validations(self):
        _prog, mo = self._create_confirmed_program_and_mo()
        log = self.env['knitting.production.log'].create({
            'production_id': mo.id,
            'rpm': 30.0,
        })
        self.assertEqual(log.machine_id, self.weft_machine)
        self.assertEqual(log.operator_id, self.operator)
        self.assertEqual(log.state, 'draft')

        t0 = fields.Datetime.now() - timedelta(hours=2)
        log.write({
            'state': 'running',
            'start_time': t0,
            'last_resume_time': t0,
        })
        log.action_pause()
        self.assertEqual(log.state, 'paused')
        self.assertGreater(log.accumulated_seconds, 7000.0)
        self.assertGreater(log.duration_hours, 1.9)

        # Stopping with 0 produced and 0 waste raises ValidationError
        with self.assertRaises(ValidationError):
            log.action_stop()

        log.produced_qty = 50.0
        log.action_stop()
        self.assertEqual(log.state, 'done')

        with self.assertRaises(ValidationError):
            log.rpm = -1.0

        with self.assertRaises(ValidationError):
            log.produced_qty = -5.0

        with self.assertRaises(ValidationError):
            log.write({'end_time': log.start_time - timedelta(minutes=5)})

    def test_06_machine_break_time_validation(self):
        _prog, mo = self._create_confirmed_program_and_mo()
        now = fields.Datetime.now()
        with self.assertRaises(ValidationError):
            self.env['knitting.machine.break'].create({
                'production_id': mo.id,
                'reason_id': self.break_reason.id,
                'start_time': now,
                'end_time': now - timedelta(minutes=10),
            })
        with self.assertRaises(ValidationError):
            self.env['knitting.machine.break'].create({
                'production_id': mo.id,
                'reason_id': self.break_reason.id,
                'start_time': now + timedelta(minutes=10),
            })
        with self.assertRaises(ValidationError):
            self.env['knitting.machine.break'].create({
                'production_id': mo.id,
                'reason_id': self.break_reason.id,
                'start_time': now - timedelta(minutes=10),
                'end_time': now + timedelta(minutes=10),
            })

    def test_07_machine_break_completed_order_validation(self):
        lot = self.env['stock.lot'].create({
            'name': 'LOT-BRK-DONE',
            'product_id': self.yarn_cotton.id,
        })
        self._add_stock(self.yarn_cotton, 200.0, lot=lot)
        _prog, mo = self._create_confirmed_program_and_mo(preferred_lot=lot)
        mo.action_start_knitting()
        log = mo.production_log_ids
        log.write({
            'start_time': fields.Datetime.now() - timedelta(minutes=30),
            'produced_qty': 100.0,
        })
        brk = self.env['knitting.machine.break'].create({
            'production_id': mo.id,
            'reason_id': self.break_reason.id,
            'start_time': fields.Datetime.now() - timedelta(minutes=20),
            'end_time': fields.Datetime.now() - timedelta(minutes=10),
        })
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')

        with self.assertRaises(ValidationError):
            self.env['knitting.machine.break'].create({
                'production_id': mo.id,
                'reason_id': self.break_reason.id,
                'start_time': fields.Datetime.now() - timedelta(minutes=5),
            })

        with self.assertRaises(ValidationError):
            brk.write({'remarks': 'Updated after done'})
