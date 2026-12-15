# -*- coding: utf-8 -*-
from datetime import date, datetime

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileCapaCommon


@tagged('post_install', '-at_install')
class TestTextileDeviation(TextileCapaCommon):
    """Deviation numbering, deadlines, investigation, CAPA gating, and lot disposition."""

    def test_01_numbering_and_deadline(self):
        dev = self.create_deviation(classification='critical')
        self.assertTrue(dev.name.startswith('DEV/'))
        self.assertEqual(dev.raised_by, self.operator)
        dev.sudo().write({'raised_on': datetime(2026, 1, 1, 9, 0)})
        self.assertEqual(dev.deadline_date, date(2026, 1, 4))
        dev.classification = 'minor'
        self.assertEqual(dev.deadline_date, date(2026, 1, 15))
        with self.assertRaises(UserError):
            dev.name = 'DEV-EDITED'
        dev.sudo().raised_on = False
        self.assertFalse(dev.deadline_date)

    def test_02_investigate_raises_corrective_capa(self):
        dev = self.create_deviation()
        with self.assertRaises(UserError):
            dev.with_user(self.operator).action_investigate()
        dev.with_user(self.qc_manager).action_investigate()
        self.assertEqual(dev.status, 'under_investigation')
        capa = dev.capa_ids
        self.assertEqual(len(capa), 1)
        self.assertEqual(
            (capa.capa_type, capa.assigned_to, capa.due_date),
            ('corrective', self.qc_manager, dev.deadline_date),
        )
        self.assertEqual((dev.capa_count, dev.preventive_capa_count), (1, 0))
        self.assertFalse(dev.all_capas_closed)
        with self.assertRaises(UserError):
            dev.with_user(self.qc_manager).action_investigate()

    def test_03_close_requires_manager_disposition_and_closed_capas(self):
        dev = self.create_deviation()
        with self.assertRaises(UserError):
            dev.with_user(self.qc_manager).action_close()
        dev.with_user(self.qc_manager).action_investigate()
        with self.assertRaises(UserError):
            dev.with_user(self.operator).action_close()
        with self.assertRaises(UserError):
            dev.with_user(self.qc_manager).action_close()
        dev.with_user(self.qc_manager).disposition = 'release'
        with self.assertRaises(UserError):
            dev.with_user(self.qc_manager).action_close()
        self.close_capa(dev.capa_ids)
        self.assertTrue(dev.all_capas_closed)
        dev.with_user(self.qc_manager).action_close()
        self.assertEqual(dev.status, 'closed')
        self.assertEqual(dev.closed_by, self.qc_manager)

    def test_04_close_without_capa_blocked(self):
        dev = self.create_deviation()
        dev.sudo().write({'status': 'under_investigation', 'disposition': 'release'})
        with self.assertRaises(UserError):
            dev.with_user(self.qc_manager).action_close()

    def test_05_reject_disposition_marks_lot_and_warns_without_location(self):
        lot = self.create_lot('DEV-LOT-NO-LOC')
        dev = self.investigated(lot_id=lot.id)
        self.company.textile_rejected_location_id = False
        self.close_capa(dev.capa_ids)
        dev.with_user(self.qc_manager).disposition = 'reject'
        dev.with_user(self.qc_manager).action_close()
        self.assertEqual(lot.textile_lot_status, 'rejected')
        self.assertTrue(any('no Rejected Material Location' in m.body for m in dev.message_ids))

    def test_06_reject_disposition_segregates_lot_stock(self):
        lot = self.create_lot('DEV-LOT-MOVE')
        self.env['stock.quant']._update_available_quantity(
            self.yarn, self.warehouse.lot_stock_id, 50.0, lot_id=lot
        )
        dev = self.investigated(lot_id=lot.id)
        self.close_capa(dev.capa_ids)
        dev.with_user(self.qc_manager).disposition = 'reject'
        dev.with_user(self.qc_manager).action_close()
        self.assertEqual(lot.textile_lot_status, 'rejected')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.yarn, self.warehouse.lot_stock_id, lot_id=lot
            ),
            0.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.yarn, self.rejected_location, lot_id=lot
            ),
            50.0,
        )

