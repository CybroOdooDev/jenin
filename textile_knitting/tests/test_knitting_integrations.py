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

from .common import KnittingTestCommon


@tagged('post_install', '-at_install')
class TestKnittingIntegrations(KnittingTestCommon):

    def test_01_sale_order_knitting_planning_and_actions(self):
        customer = self.env['res.partner'].create({'name': 'Test Garment Buyer'})
        order = self.env['sale.order'].create({
            'partner_id': customer.id,
            'order_line': [
                Command.create({
                    'product_id': self.greige_fabric.id,
                    'product_uom_qty': 80.0,
                    'textile_process_type': 'knitting',
                }),
            ],
        })
        self.assertTrue(order.has_knitting_lines)
        self.assertEqual(order.knitting_program_count, 0)

        order.action_create_textile_plannings()
        self.assertEqual(order.knitting_program_count, 1)
        action_single = order.action_view_knitting_programs()
        self.assertEqual(action_single['view_mode'], 'form')
        self.assertEqual(action_single['res_id'], order.order_line.knitting_program_id.id)

        order.write({
            'order_line': [
                Command.create({
                    'product_id': self.greige_fabric.id,
                    'product_uom_qty': 40.0,
                    'textile_process_type': 'knitting',
                }),
            ],
        })
        order.action_create_textile_plannings()
        self.assertEqual(order.knitting_program_count, 2)
        action_multi = order.action_view_knitting_programs()
        self.assertEqual(action_multi['view_mode'], 'list,form')

    def test_02_purchase_order_knitting_links_and_actions(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')
        program = self._create_program(planned_qty=50.0)
        program.action_confirm()
        program.action_create_knitting_order()
        mo = program.production_ids[0]

        po = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'knitting_program_id': program.id,
            'knitting_production_id': mo.id,
            'order_line': [
                Command.create({
                    'product_id': self.yarn_cotton.id,
                    'product_qty': 25.0,
                    'price_unit': 260.0,
                }),
            ],
        })
        self.assertEqual(po.knitting_production_count, 1)
        act_single = po.action_view_knitting_productions()
        self.assertEqual(act_single['view_mode'], 'form')
        self.assertEqual(act_single['res_id'], mo.id)

        po.button_cancel()
        self.assertEqual(po.knitting_production_count, 0)
        act_empty = po.action_view_knitting_productions()
        self.assertEqual(act_empty['view_mode'], 'list,form')

    def test_03_product_template_yarn_onchange(self):
        product_tmpl = self.env['product.template'].new({
            'name': 'Test Onchange Yarn',
            'is_material': True,
            'material_type': 'yarn',
        })
        product_tmpl._onchange_material_type()
        self.assertEqual(product_tmpl.tracking, 'lot')

    def test_04_program_and_production_view_actions(self):
        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'True')
        self.env['ir.config_parameter'].sudo().set_param('textile_base.create_mo_on_receipt', 'False')
        self.env['ir.config_parameter'].sudo().set_param('textile_knitting.enable_batch_assignment', 'False')
        program = self._create_program(planned_qty=60.0)
        req_action = program.action_create_material_requisition()
        self.assertEqual(req_action['res_model'], 'knitting.material.requisition')
        self.assertEqual(program.action_view_requisitions()['view_mode'], 'form')
        self.assertEqual(program.action_view_purchase_orders()['res_model'], 'purchase.order')

        program.action_confirm()
        with self.assertRaises(UserError):
            program.action_create_knitting_order()

        self.env['ir.config_parameter'].sudo().set_param('textile_base.enable_material_requisition', 'False')
        program.action_create_knitting_order()
        self.assertEqual(program.action_view_knitting_orders()['view_mode'], 'form')

        mo = program.production_ids[0]
        self.assertEqual(mo.action_view_production_logs()['res_model'], 'knitting.production.log')
        self.assertEqual(mo.action_view_machine_breaks()['res_model'], 'knitting.machine.break')
