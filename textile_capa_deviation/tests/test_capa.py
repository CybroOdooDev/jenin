# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileCapaCommon


@tagged('post_install', '-at_install')
class TestTextileCapa(TextileCapaCommon):
    """CAPA lifecycle, root cause inheritance/override, and preventive module lock."""

    def test_01_capa_lifecycle_and_immutability(self):
        dev = self.investigated(root_cause='Worn yarn guide')
        capa = dev.capa_ids.with_user(self.qc_manager)
        self.assertTrue(capa.name.startswith('CAPA/'))
        self.assertEqual(capa.root_cause, 'Worn yarn guide')
        self.assertEqual(capa.deviation_count, 1)
        self.assertEqual(capa.action_view_deviation()['res_id'], dev.id)

        with self.assertRaises(UserError):
            capa.with_user(self.operator).action_start()
        with self.assertRaises(UserError):
            capa.action_verify()
        with self.assertRaises(UserError):
            capa.action_close()

        capa.action_start()
        self.assertEqual(capa.status, 'in_progress')
        with self.assertRaises(UserError):
            capa.action_start()
        with self.assertRaises(UserError):
            capa.action_verify()

        capa.effectiveness_conclusion = 'No recurrence in 3 batches'
        capa.action_verify()
        self.assertEqual(capa.status, 'verified')

        with self.assertRaises(UserError):
            capa.action_close()

        capa.action_plan = 'Replace guides and inspect weekly'
        capa.action_close()
        self.assertEqual((capa.status, capa.closed_by), ('closed', self.qc_manager))
        self.assertTrue(capa.closed_on)

        with self.assertRaises(UserError):
            capa.status = 'open'

    def test_02_close_requires_root_cause(self):
        capa = self.investigated().capa_ids.with_user(self.qc_manager)
        capa.write({'action_plan': 'Plan', 'effectiveness_conclusion': 'OK'})
        capa.action_start()
        capa.action_verify()
        with self.assertRaises(UserError):
            capa.action_close()

    def test_03_root_cause_override_and_reset(self):
        dev = self.investigated(root_cause='Worn yarn guide')
        capa = dev.capa_ids.with_user(self.qc_manager)
        capa.root_cause = 'Operator tension setting'
        self.assertTrue(capa.root_cause_overridden)

        dev.sudo().root_cause = 'Damaged creel guide'
        self.assertEqual(capa.root_cause, 'Operator tension setting')

        capa.root_cause = ''
        self.assertFalse(capa.root_cause_overridden)
        self.assertEqual(capa.root_cause, 'Damaged creel guide')

        capa.root_cause = 'Temporary override'
        capa.action_follow_deviation_root_cause()
        self.assertFalse(capa.root_cause_overridden)
        self.assertEqual(capa.root_cause, 'Damaged creel guide')

    def test_04_preventive_locked_without_preventive_addon(self):
        if 'textile.capa.check' in self.env:
            self.skipTest('textile_capa_preventive is installed in this database.')
        capa = self.investigated().capa_ids.with_user(self.qc_manager)
        capa.capa_type = 'preventive'
        self.assertTrue(capa.preventive_module_missing)
        self.assertFalse(capa.preventive_managed)
        self.assertIn('No recurring checks', capa.effectiveness_check)
        with self.assertRaises(UserError):
            capa.action_start()
        self.assertEqual(capa.status, 'open')
        capa.capa_type = 'corrective'
        capa.action_start()
        self.assertEqual(capa.status, 'in_progress')

