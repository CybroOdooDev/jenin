# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextilePreventiveCommon


@tagged('post_install', '-at_install')
class TestTextilePreventiveChecks(TextilePreventiveCommon):
    """Completing preventive surveillance checks, write guards, findings, and QC links."""

    def setUp(self):
        super().setUp()
        self.capa = self.preventive_capa(
            trigger_type='time',
            interval_count=1,
            interval_uom='month',
            cycle_count=3,
        )
        self.capa.sudo().assigned_to = self.operator
        self.capa.action_start()
        self.check = self.capa.check_ids

    def test_01_owner_records_ok_and_write_guards(self):
        stranger = self.operator.copy({'login': 'textile_capa_stranger'})
        check = self.check.with_user(self.operator)
        self.assertEqual(check.owner_id, self.operator)
        self.assertIn('#1', check.name)

        with self.assertRaises(UserError):
            check.action_record_ok()

        check.finding = 'Yarn cones dry and within tolerance'
        with self.assertRaises(UserError):
            check.with_user(stranger).action_record_ok()

        with self.assertRaises(UserError):
            check.state = 'done'

        check.action_record_ok()
        self.assertEqual(
            (check.state, check.outcome, check.completed_by),
            ('done', 'ok', self.operator),
        )
        with self.assertRaises(UserError):
            check.finding = 'Edited after closure'
        with self.assertRaises(UserError):
            check.action_record_ok()

    def test_02_finding_raises_linked_deviation(self):
        check = self.check.with_user(self.operator)
        with self.assertRaises(UserError):
            check.action_raise_finding()
        check.finding = 'Moisture 9.5% on sample cones'
        check.action_raise_finding()
        dev = check.deviation_id
        self.assertEqual(
            (dev.source_capa_id, dev.source_capa_check_id),
            (self.capa, check),
        )
        self.assertIn('Moisture 9.5% on sample cones', dev.description)
        self.assertEqual(self.capa.check_finding_count, 1)
        self.assertEqual(check.action_view_deviation()['res_id'], dev.id)

    def test_03_not_applicable_requires_reason(self):
        check = self.check.with_user(self.qc_manager)
        with self.assertRaises(UserError):
            check.action_not_applicable()
        check.finding = 'Machine decommissioned'
        check.action_not_applicable()
        self.assertEqual(check.state, 'not_applicable')

    def test_04_raise_surveillance_quality_check(self):
        capa = self.preventive_capa(lot_name='LOT-SURV-QC', cycle_count=2)
        capa.action_start()
        lot = self.create_lot('LOT-SURV-OBS', product=self.yarn)
        self.completed_quality_check(product=self.yarn, lot=lot, pass_check=True)
        check = capa.check_ids
        with self.assertRaises(UserError):
            check.with_user(self.operator).action_create_surveillance_check()
        action = check.with_user(self.qc_manager).action_create_surveillance_check()
        qc = self.env['textile.quality.check'].browse(action['res_id'])
        self.assertEqual((qc.capa_check_id, qc.capa_check_capa_id, qc.product_id), (check, capa, self.yarn))
        self.assertEqual(check.surveillance_check_count, 1)
        self.assertEqual(
            check.action_view_surveillance_checks()['domain'],
            [('capa_check_id', '=', check.id)],
        )

