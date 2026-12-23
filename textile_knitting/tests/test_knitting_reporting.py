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
from odoo.tests.common import tagged

from .common import KnittingTestCommon


@tagged('post_install', '-at_install')
class TestKnittingReporting(KnittingTestCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')

        cls.program = cls._create_program(cls)
        cls.program.action_confirm()
        cls.program.action_create_knitting_order()
        cls.mo = cls.program.production_ids

        now = fields.Datetime.now()
        cls.log = cls.env['knitting.production.log'].create({
            'production_id': cls.mo.id,
            'machine_id': cls.weft_machine.id,
            'operator_id': cls.operator.id,
            'start_time': now - timedelta(hours=1),
            'end_time': now,
            'rpm': 28.0,
            'produced_qty': 98.0,
            'waste_qty': 2.0,
            'state': 'done',
        })
        cls.machine_break = cls.env['knitting.machine.break'].create({
            'production_id': cls.mo.id,
            'machine_id': cls.weft_machine.id,
            'operator_id': cls.operator.id,
            'reason_id': cls.break_reason.id,
            'start_time': now - timedelta(minutes=20),
            'end_time': now - timedelta(minutes=10),
            'remarks': 'Cones changed',
        })
        cls.requisition = cls.env['knitting.material.requisition'].create({
            'program_id': cls.program.id,
            'line_ids': [Command.create({
                'product_id': cls.yarn_cotton.id,
                'requested_qty': 102.0,
                'uom_id': cls.kg_uom.id,
            })],
        })
        cls.requisition.action_submit()

    def test_01_dashboard_data(self):
        data = self.env['knitting.dashboard'].get_dashboard_data('this_month')
        self.assertIn('kpis', data)
        self.assertIn('charts', data)
        self.assertIn('programmes', data)
        self.assertIn('floor', data)
        self.assertIn('wastage', data)
        self.assertIn('domains', data)

        self.assertGreaterEqual(data['kpis']['active_programmes'], 1)
        self.assertGreaterEqual(data['kpis']['pending_requisitions'], 1)
        self.assertGreaterEqual(data['floor']['total_logged_hours'], 1.0)
        self.assertGreaterEqual(data['floor']['total_break_minutes'], 10.0)
        self.assertGreaterEqual(data['wastage']['total_logged_qty'], 98.0)

        data_all = self.env['knitting.dashboard'].get_dashboard_data('all')
        self.assertGreaterEqual(data_all['programmes']['weft_count'], 1)

    def test_02_report_wizard_payloads_and_xlsx(self):
        Wizard = self.env['knitting.report.wizard']
        for report_type in ('program', 'production', 'production_log', 'machine_break', 'material_requisition'):
            wizard = Wizard.create({
                'report_type': report_type,
                'machine_ids': [Command.set([self.weft_machine.id])],
            })
            payload = wizard._get_report_payload()
            self.assertTrue(payload['title'])
            self.assertTrue(payload['columns'])
            self.assertGreaterEqual(len(payload['rows']), 1)
            self.assertEqual(len(wizard._get_report_lines()), len(payload['rows']))

            action = wizard.action_print_xlsx()
            self.assertEqual(action['type'], 'ir.actions.act_url')
            self.assertIn('/web/content/', action['url'])
