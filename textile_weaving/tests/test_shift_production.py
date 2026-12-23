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
class TestWeavingShiftProduction(TransactionCase):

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
            'name': 'Shift Test Greige Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'Shift Test Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'Shift Test Loom 01',
            'company_id': cls.company.id,
        })
        cls.operator = cls.env['hr.employee'].create({
            'name': 'Shift Test Operator',
            'company_id': cls.company.id,
        })

        plan = cls.env['textile.production.planning'].create({
            'fabric_id': cls.fabric.id,
            'planned_length': 300.0,
            'planned_length_uom_id': cls.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': cls.yarn.id,
                    'ends': 2000,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 30.0,
                }),
            ],
        })
        plan.action_confirm()
        cls.mo = plan.production_id

    def test_01_shift_entry_confirm_updates_mo_totals(self):
        """Confirming a shift entry updates total_shift_produced_qty on the Weaving Order."""
        entry = self.env['textile.weaving.shift.entry'].create({
            'production_id': self.mo.id,
            'workcenter_id': self.workcenter.id,
            'operator_id': self.operator.id,
            'shift': 'shift_a',
            'produced_qty': 125.0,
            'waste_qty': 4.0,
            'downtime_minutes': 15.0,
        })
        entry.action_confirm()

        self.assertNotEqual(entry.name, 'New')
        self.assertEqual(entry.state, 'confirmed')
        self.assertAlmostEqual(self.mo.total_shift_produced_qty, 125.0)
