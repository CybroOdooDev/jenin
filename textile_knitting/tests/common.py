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
from odoo.tests.common import TransactionCase


class KnittingTestCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1
        )
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.meter_uom = cls.env.ref('uom.product_uom_meter')
        cls.unit_uom = cls.env.ref('uom.product_uom_unit')

        cls.vendor = cls.env['res.partner'].create({
            'name': 'Test Yarn Spinning Mills',
            'is_vendors': True,
        })

        cls.greige_fabric = cls.env['product.template'].create({
            'name': 'Test Single Jersey Greige',
            'type': 'consu',
            'is_storable': True,
            'is_material': True,
            'material_type': 'greige_fabric',
            'material_composition': '100% Cotton',
            'material_spec': '30s Combed',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.yarn_cotton = cls.env['product.template'].create({
            'name': 'Test 30s Cotton Yarn',
            'type': 'consu',
            'is_storable': True,
            'is_material': True,
            'material_type': 'yarn',
            'material_spec': '30/1 Ne',
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
            'standard_price': 250.0,
            'seller_ids': [Command.create({
                'partner_id': cls.vendor.id,
                'price': 260.0,
            })],
        }).product_variant_id

        cls.yarn_lycra = cls.env['product.template'].create({
            'name': 'Test 40D Lycra Yarn',
            'type': 'consu',
            'is_storable': True,
            'is_material': True,
            'material_type': 'yarn',
            'material_spec': '40D',
            'uom_id': cls.kg_uom.id,
            'standard_price': 400.0,
            'seller_ids': [Command.create({
                'partner_id': cls.vendor.id,
                'price': 420.0,
            })],
        }).product_variant_id

        cls.weft_machine = cls.env['mrp.workcenter'].create({
            'name': 'Circular Knit Machine 01',
            'code': 'CKM-01',
            'is_knitting_machine': True,
            'knitting_type': 'weft',
            'max_capacity': 100.0,
        })
        cls.weft_machine_2 = cls.env['mrp.workcenter'].create({
            'name': 'Circular Knit Machine 02',
            'code': 'CKM-02',
            'is_knitting_machine': True,
            'knitting_type': 'weft',
            'max_capacity': 100.0,
        })
        cls.warp_machine = cls.env['mrp.workcenter'].create({
            'name': 'Warp Knit Machine 01',
            'code': 'WKM-01',
            'is_knitting_machine': True,
            'knitting_type': 'warp',
            'max_capacity': 150.0,
        })
        cls.non_knitting_wc = cls.env['mrp.workcenter'].create({
            'name': 'Packing Station',
            'code': 'PACK-01',
            'is_knitting_machine': False,
        })

        cls.operator = cls.env['hr.employee'].create({
            'name': 'Test Knitter Operator',
        })

        cls.knit_structure = cls.env['knitting.knit.structure'].create({
            'name': 'Test Single Jersey',
            'code': 'TSJ',
        })
        cls.break_reason = cls.env['knitting.break.reason'].create({
            'name': 'Test Yarn Breakage',
            'code': 'TYB',
        })

    def _add_stock(self, product, qty, lot=None):
        vals = {
            'product_id': product.id,
            'location_id': self.warehouse.lot_stock_id.id,
            'inventory_quantity': qty,
        }
        if lot:
            vals['lot_id'] = lot.id
        quant = self.env['stock.quant'].create(vals)
        quant.action_apply_inventory()
        return quant

    def _create_program(self, **kwargs):
        vals = {
            'product_id': self.greige_fabric.id,
            'planned_qty': 100.0,
            'uom_id': self.kg_uom.id,
            'knitting_type': 'weft',
            'machine_id': self.weft_machine.id,
            'operator_id': self.operator.id,
            'knit_structure_id': self.knit_structure.id,
            'fabric_form': 'tubular',
            'target_gsm': 180.0,
            'target_width': 36.0,
            'rpm': 28.0,
            'expected_wastage_pct': 2.0,
            'yarn_line_ids': [Command.create({
                'yarn_product_id': self.yarn_cotton.id,
                'yarn_pct': 100.0,
                'required_qty': 102.0,
                'uom_id': self.kg_uom.id,
            })],
        }
        vals.update(kwargs)
        return self.env['knitting.program'].create(vals)
