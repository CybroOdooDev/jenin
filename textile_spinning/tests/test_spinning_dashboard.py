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
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSpinningDashboard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')

        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.yarn = cls.env['product.template'].create({
            'name': 'Dash Test Spun Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.raw_fiber = cls.env['product.template'].create({
            'name': 'Dash Test Raw Fiber',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Dash Test Ring Frame',
            'spinning_stage': 'ring_spinning',
            'company_id': cls.company.id,
        })

        plan = cls.env['textile.spinning.plan'].create({
            'yarn_id': cls.yarn.id,
            'planned_qty': 150.0,
            'uom_id': cls.kg_uom.id,
            'mixing_line_ids': [
                Command.create({
                    'fiber_id': cls.raw_fiber.id,
                    'blend_percent': 100.0,
                }),
            ],
        })
        plan.action_confirm()
        entry = cls.env['textile.spinning.shift.entry'].create({
            'production_id': plan.production_id.id,
            'workcenter_id': cls.workcenter.id,
            'shift': 'shift_b',
            'produced_qty': 65.0,
            'waste_qty': 2.0,
            'downtime_minutes': 5.0,
        })
        entry.action_confirm()

    def test_01_spinning_dashboard_payload(self):
        """get_spinning_dashboard_data returns expected sections and shift totals."""
        data = self.env['textile.spinning.plan'].get_spinning_dashboard_data('month')
        self.assertEqual(data['period'], 'month')
        for key in ('planning', 'manufacturing', 'shift', 'machines', 'daily_trend', 'active_mos'):
            self.assertIn(key, data)
        self.assertGreaterEqual(data['shift']['total_produced'], 65.0)

    def test_02_direct_spinning_order_counted(self):
        """Spinning orders created directly with is_spinning_order=True are counted."""
        before = self.env['textile.spinning.plan'].get_spinning_dashboard_data('month')
        self.env['mrp.production'].create({
            'product_id': self.yarn.id,
            'product_qty': 40.0,
            'product_uom_id': self.kg_uom.id,
            'is_spinning_order': True,
        })
        after = self.env['textile.spinning.plan'].get_spinning_dashboard_data('month')
        self.assertEqual(after['manufacturing']['total'], before['manufacturing']['total'] + 1)
