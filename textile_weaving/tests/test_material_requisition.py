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
class TestWeavingMaterialRequisition(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env['ir.config_parameter'].sudo().set_param(
            'textile_base.enable_material_requisition', 'True'
        )
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.meter_uom = cls.env.ref('uom.product_uom_meter', raise_if_not_found=False) or cls.kg_uom

        cls.fabric = cls.env['product.template'].create({
            'name': 'Req Test Greige Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'Req Test Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.plan = cls.env['textile.production.planning'].create({
            'fabric_id': cls.fabric.id,
            'planned_length': 300.0,
            'planned_length_uom_id': cls.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': cls.yarn.id,
                    'ends': 1800,
                    'yarn_count': 30.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 30.0,
                }),
            ],
        })

    def test_01_requisition_submit_and_approve(self):
        """Material requisition transitions cleanly from draft to submitted and approved."""
        req = self.env['textile.material.requisition'].create({
            'production_planning_id': self.plan.id,
            'line_ids': [
                Command.create({
                    'product_id': self.yarn.id,
                    'requested_qty': 30.0,
                }),
            ],
        })
        self.assertNotEqual(req.name, 'New')
        self.assertEqual(req.state, 'draft')

        req.action_submit()
        self.assertEqual(req.state, 'submitted')

        req.action_approve()
        self.assertEqual(req.state, 'approved')

        req.action_cancel()
        self.assertEqual(req.state, 'cancelled')
        req.action_reset_to_draft()
        self.assertEqual(req.state, 'draft')
