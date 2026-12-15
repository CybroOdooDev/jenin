# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestWeavingMrpProduction(TransactionCase):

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
            'name': 'MO Test Greige Fabric',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.meter_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'MO Test Warp Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'MO Test Loom 01',
            'company_id': cls.company.id,
        })
        cls.operator = cls.env['hr.employee'].create({
            'name': 'MO Test Weaving Operator',
            'company_id': cls.company.id,
        })

    def _create_confirmed_mo(self):
        plan = self.env['textile.production.planning'].create({
            'fabric_id': self.fabric.id,
            'planned_length': 200.0,
            'planned_length_uom_id': self.meter_uom.id,
            'line_ids': [
                Command.create({
                    'yarn_id': self.yarn.id,
                    'ends': 1600,
                    'yarn_count': 40.0,
                    'yarn_count_unit': 'ne',
                    'required_quantity': 20.0,
                }),
            ],
            'operation_line_ids': [
                Command.create({
                    'name': 'Weaving',
                    'sequence': 10,
                    'workcenter_id': self.workcenter.id,
                    'time_cycle_manual': 45.0,
                }),
            ],
        })
        plan.action_confirm()
        return plan.production_id

    def test_01_start_requires_operator(self):
        """Starting a Weaving Order without an operator raises UserError."""
        mo = self._create_confirmed_mo()
        with self.assertRaises(UserError):
            mo.action_start()

        mo.weaving_operator_id = self.operator
        mo.action_start()
        self.assertTrue(mo.shift_entry_ids)

    def test_02_mark_done_requires_shift_output(self):
        """Completing a Weaving Order without shift produced quantity raises UserError."""
        mo = self._create_confirmed_mo()
        with self.assertRaises(UserError):
            mo.button_mark_done()
