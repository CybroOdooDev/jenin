# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextilePreventiveCommon


@tagged('post_install', '-at_install')
class TestTextilePreventiveSchedule(TextilePreventiveCommon):
    """Scope matching, check-triggered & time-triggered campaigns, permanent controls, and restart."""

    def test_01_batch_trigger_scope_and_non_blocking_surveillance(self):
        capa = self.preventive_capa(
            product=self.greige,
            lot_name='GRG-PREV-01',
            trigger_type='batch',
            cycle_count=2,
            control_nature='campaign',
        )
        capa.root_cause = 'Loom warp tension drift'
        capa.action_start()
        self.assertEqual(capa.check_count, 0)
        self.assertTrue(capa.backstop_date)

        mo = self.env['mrp.production'].create({
            'product_id': self.greige.id,
            'product_qty': 20.0,
            'uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })
        mo.action_confirm()
        qc1 = self.completed_quality_check(product=self.greige, production=mo, pass_check=True)
        # Re-writing the same check must not create a duplicate check
        qc1.write({'additional_note': 'Double-check note'})
        self.assertEqual(capa.check_count, 1)
        self.assertTrue(mo.textile_under_surveillance)
        self.assertEqual(mo.textile_surveillance_count, 1)

        # Surveillance marker is non-blocking: MO can still be completed
        mo.qty_producing = 20.0
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')

        # Unrelated product check is ignored by scope
        self.completed_quality_check(product=self.yarn, pass_check=True)
        self.assertEqual(capa.check_count, 1)

        # Second matching check completes planned count (cannot verify while checks are pending)
        self.completed_quality_check(product=self.greige, pass_check=True)
        self.assertEqual(capa.check_count, 2)
        capa.effectiveness_conclusion = 'Both batches passed'
        with self.assertRaises(UserError):
            capa.action_verify()

        for chk in capa.check_ids:
            chk.with_user(self.qc_manager).finding = 'All measurements within tolerance'
            chk.with_user(self.qc_manager).action_record_ok()

        self.assertTrue(capa.effectiveness_ready)
        capa.action_verify()
        capa.action_close()
        self.assertEqual(capa.status, 'closed')

    def test_02_time_cron_overdue_block_and_permanent_control(self):
        capa = self.preventive_capa(
            trigger_type='time',
            interval_count=1,
            interval_uom='month',
            control_nature='permanent',
            review_interval_months=6,
        )
        capa.root_cause = 'Humidity drift in yarn godown'
        capa.action_start()
        self.assertEqual(capa.check_count, 1)
        first = capa.check_ids
        first.sudo().write({'due_date': fields.Date.context_today(self) - timedelta(days=2)})
        self.assertTrue(first.is_overdue)
        self.assertEqual(capa.check_overdue_count, 1)

        # Cron leaves overdue pending checks alone and doesn't stack new pending checks
        self.env['textile.capa']._cron_textile_preventive_checks()
        self.assertEqual(capa.check_count, 1)

        first.with_user(self.qc_manager).finding = 'Godown RH at 62% OK'
        first.with_user(self.qc_manager).action_record_ok()
        self.assertTrue(capa.effectiveness_ready)

        # Next cron creates the next permanent occurrence
        self.env['textile.capa']._cron_textile_preventive_checks()
        self.assertEqual(capa.check_count, 2)

        capa.effectiveness_conclusion = 'Permanent humidity audit active'
        capa.action_verify()
        with self.assertRaises(UserError):
            capa.action_close()

        capa.handover_owner_id = self.operator
        capa.action_close()
        self.assertEqual(capa.status, 'closed')
        pending = capa.check_ids.filtered(lambda c: c.state == 'pending')
        self.assertEqual(pending.owner_id, self.operator)

        # Periodic review cron creates activity when review_date is reached
        capa.sudo().review_date = fields.Date.context_today(self)
        self.env['textile.capa']._cron_textile_preventive_checks()
        self.assertTrue(capa.activity_ids.filtered(lambda a: a.user_id == self.operator))

    def test_03_restart_cycle_supersedes_earlier_checks(self):
        capa = self.preventive_capa(
            trigger_type='time',
            interval_count=1,
            interval_uom='month',
            cycle_count=2,
            control_nature='campaign',
        )
        capa.action_start()
        first = capa.check_ids
        wizard_action = capa.action_restart_cycle()
        self.assertEqual(wizard_action['res_model'], 'textile.capa.restart.wizard')
        wiz = self.env['textile.capa.restart.wizard'].with_user(self.qc_manager).create({
            'capa_id': capa.id,
            'reason': 'Recalibrated yarn guide; restart stability verification',
        })
        wiz.action_confirm()
        self.assertTrue(first.superseded)
        self.assertEqual(first.state, 'not_applicable')
        self.assertEqual(capa.check_count, 2)
        self.assertEqual(len(capa._active_checks()), 1)

    def test_04_cancel_mo_voids_pending_surveillance_checks(self):
        capa = self.preventive_capa(
            product=self.greige,
            lot_name='GRG-CANCEL-01',
            trigger_type='batch',
            cycle_count=3,
            control_nature='campaign',
        )
        capa.action_start()
        mo = self.env['mrp.production'].create({
            'product_id': self.greige.id,
            'product_qty': 10.0,
            'uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })
        mo.action_confirm()
        self.completed_quality_check(product=self.greige, production=mo, pass_check=True)
        chk = capa.check_ids
        self.assertEqual(chk.state, 'pending')
        mo.action_cancel()
        self.assertEqual(chk.state, 'not_applicable')

