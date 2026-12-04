# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTextileSale(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = cls.env['res.partner'].create({'name': 'Urban Garments', 'is_customer': True})
        cls.transporter = cls.env['res.partner'].create({'name': 'Blue Star', 'is_transporter': True})
        cls.fabric = cls.env['product.product'].create({
            'name': 'Navy Poplin',
            'type': 'consu',
            'is_material': True,
            'material_type': 'finished_fabric',
        })

    def _make_order(self, partner=None, **line_vals):
        line = {
            'product_id': self.fabric.id,
            'product_uom_qty': 10.0,
            'textile_shade': 'Navy',
            'textile_gsm': 120.0,
            'textile_width': 58.0,
        }
        line.update(line_vals)
        return self.env['sale.order'].create({
            'partner_id': (partner or self.buyer).id,
            'is_textile_order': True,
            'transporter_id': self.transporter.id,
            'order_line': [Command.create(line)],
        })

    def test_01_non_buyer_cannot_confirm(self):
        partner = self.env['res.partner'].create({'name': 'Not A Buyer'})
        with self.assertRaises(UserError):
            self._make_order(partner=partner).action_confirm()

    def test_02_fabric_details_required(self):
        with self.assertRaises(UserError):
            self._make_order(textile_shade=False).action_confirm()

    def test_03_ordinary_order_is_not_checked(self):
        partner = self.env['res.partner'].create({'name': 'Walk In'})
        order = self._make_order(partner=partner, textile_shade=False)
        order.is_textile_order = False
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_04_delivery_gets_transporter_and_shade(self):
        order = self._make_order()
        order.action_confirm()
        self.assertEqual(order.picking_ids.transporter_id, self.transporter)
        self.assertEqual(order.picking_ids.move_ids.textile_shade, 'Navy')

    def test_05_failed_check_blocks_delivery(self):
        order = self._make_order()
        order.action_confirm()
        picking = order.picking_ids
        self.env['textile.quality.check'].create({
            'picking_id': picking.id,
            'product_id': self.fabric.id,
            'company_id': picking.company_id.id,
        }).do_fail()
        with self.assertRaisesRegex(UserError, 'Failed quality checks'):
            picking.button_validate()
        self.assertNotEqual(picking.state, 'done')

    def test_06_commission_range(self):
        with self.assertRaises(ValidationError):
            self._make_order().broker_commission = 150.0
