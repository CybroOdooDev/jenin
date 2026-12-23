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
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSpinningMrpProduction(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        cls.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')

        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.yarn = cls.env['product.template'].create({
            'name': 'MO Test Spun Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.raw_fiber = cls.env['product.template'].create({
            'name': 'MO Test Raw Fiber',
            'is_material': True,
            'material_type': 'raw_fiber',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'MO Test Ring Frame',
            'spinning_stage': 'ring_spinning',
            'company_id': cls.company.id,
        })
        cls.operator = cls.env['hr.employee'].create({
            'name': 'MO Test Spinning Operator',
            'company_id': cls.company.id,
        })

    def _create_confirmed_mo(self):
        plan = self.env['textile.spinning.plan'].create({
            'yarn_id': self.yarn.id,
            'planned_qty': 100.0,
            'uom_id': self.kg_uom.id,
            'mixing_line_ids': [
                Command.create({
                    'fiber_id': self.raw_fiber.id,
                    'blend_percent': 100.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'stage': 'ring_spinning',
                    'name': 'Ring Spinning',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'duration_expected': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        return plan.production_id

    def test_01_start_requires_operator(self):
        """Starting a Spinning Order without an operator raises UserError."""
        mo = self._create_confirmed_mo()
        with self.assertRaises(UserError):
            mo.action_start()

        mo.spinning_operator_id = self.operator
        mo.action_start()
        self.assertTrue(mo.spinning_shift_entry_ids)

    def test_02_mark_done_requires_shift_output(self):
        """Completing a Spinning Order without shift produced quantity raises UserError."""
        mo = self._create_confirmed_mo()
        with self.assertRaises(UserError):
            mo.button_mark_done()
