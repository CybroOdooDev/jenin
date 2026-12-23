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
class TestWeavingDashboard(TransactionCase):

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
            'name': 'Dash Test Greige Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'Dash Test Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Dash Test Loom 01',
            'company_id': cls.company.id,
        })

        plan = cls.env['textile.production.planning'].create({
            'fabric_id': cls.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': cls.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': cls.yarn.id,
                    'ends': 1800,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
        })
        plan.action_confirm()
        entry = cls.env['textile.weaving.shift.entry'].create({
            'production_id': plan.production_id.id,
            'workcenter_id': cls.workcenter.id,
            'shift': 'shift_b',
            'produced_qty': 80.0,
            'waste_qty': 2.0,
            'downtime_minutes': 5.0,
        })
        entry.action_confirm()

    def test_01_weaving_dashboard_payload(self):
        """get_weaving_dashboard_data returns expected sections and shift totals."""
        data = self.env['textile.production.planning'].get_weaving_dashboard_data('month')
        self.assertEqual(data['period'], 'month')
        for key in ('planning', 'manufacturing', 'shift', 'looms', 'daily_trend', 'active_mos'):
            self.assertIn(key, data)
        self.assertGreaterEqual(data['shift']['total_produced'], 80.0)

    def test_02_direct_weaving_order_counted(self):
        """Weaving orders created directly with is_weaving_order=True are counted."""
        before = self.env['textile.production.planning'].get_weaving_dashboard_data('month')
        self.env['mrp.production'].create({
            'product_id': self.fabric.id,
            'product_qty': 50.0,
            'product_uom_id': self.meter_uom.id,
            'is_weaving_order': True,
        })
        after = self.env['textile.production.planning'].get_weaving_dashboard_data('month')
        self.assertEqual(after['manufacturing']['total'], before['manufacturing']['total'] + 1)
