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
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Unit tests for Textile Gate Pass numbering, validation rules, and PDF."""

import re
from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import new_test_user
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTextileGatepass(TransactionCase):
    """Verify gate pass rules, numbering, party labels, and QWeb output."""

    @classmethod
    def setUpClass(cls):
        """Provision partner, warehouse, and storable product for tests."""
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Gatepass Partner',
            'street': '12 Mill Road',
            'city': 'Tiruppur',
            'zip': '641601',
        })
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)],
            limit=1,
        )
        cls.product = cls.env['product.product'].create({
            'name': 'Gatepass Poplin',
            'type': 'consu',
        })

    def _make_picking(self, picking_type, qty=15.0, confirm=True):
        """Create and optionally confirm a test stock picking."""
        src = picking_type.default_location_src_id
        dest = picking_type.default_location_dest_id
        picking = self.env['stock.picking'].create({
            'partner_id': self.partner.id,
            'picking_type_id': picking_type.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'vehicle_no': 'KL-10-GP-1234',
            'vehicle_driver_name': 'Ravi',
            'driver_contact_number': '9999900000',
        })
        self.env['stock.move'].create({
            'product_id': self.product.id,
            'product_uom_qty': qty,
            'picking_id': picking.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
        })
        if confirm:
            picking.with_context(skip_quality_checks=True).action_confirm()
        return picking

    def _validate(self, picking):
        """Mark all move quantities picked and validate the picking."""
        picking = picking.with_context(
            skip_quality_checks=True,
            skip_immediate=True,
            skip_backorder=True,
        )
        picking.move_ids.quantity = picking.move_ids.product_uom_qty
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def test_01_vehicle_no_comes_from_textile_base(self):
        """Regression: gate pass must not redefine vehicle_no."""
        field = self.env['stock.picking']._fields['vehicle_no']
        self.assertEqual(field.string, 'Vehicle No.')

    def test_02_outward_blocked_until_validated(self):
        """Verify outward gate pass printing raises before validation."""
        picking = self._make_picking(self.warehouse.out_type_id)
        with self.assertRaises(UserError):
            picking.action_print_gatepass()
        self.assertFalse(picking.gatepass_no)

    def test_03_outward_after_done_gets_number(self):
        """Verify validated outward delivery gets numbered and stamped."""
        picking = self._make_picking(self.warehouse.out_type_id)
        self._validate(picking)
        action = picking.action_print_gatepass()
        self.assertEqual(action['report_name'], 'textile_gatepass.report_textile_gatepass')
        self.assertTrue(picking.gatepass_no.startswith('GP/'))
        self.assertTrue(picking.gatepass_datetime)
        self.assertEqual(picking.gatepass_print_count, 1)

    def test_04_inward_can_print_before_validation(self):
        """Verify confirmed inward receipt prints before validation."""
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        self.assertTrue(picking.gatepass_no)

    def test_05_reprint_keeps_number_and_date(self):
        """Verify reprints preserve GP number and date and mark DUPLICATE."""
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        number, stamp = picking.gatepass_no, picking.gatepass_datetime
        picking.action_print_gatepass()
        self.assertEqual(picking.gatepass_no, number)
        self.assertEqual(picking.gatepass_datetime, stamp)
        self.assertEqual(picking.gatepass_print_count, 2)
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            picking.ids,
        )
        self.assertIn('(DUPLICATE)', html.decode())

    def test_06_numbers_are_sequential_and_unique(self):
        """Verify consecutive gate passes receive distinct sequence numbers."""
        first = self._make_picking(self.warehouse.in_type_id)
        second = self._make_picking(self.warehouse.in_type_id)
        first.action_print_gatepass()
        second.action_print_gatepass()
        self.assertNotEqual(first.gatepass_no, second.gatepass_no)

    def test_07_draft_and_cancelled_blocked(self):
        """Verify draft and cancelled transfers cannot print gate passes."""
        draft = self._make_picking(self.warehouse.in_type_id, confirm=False)
        with self.assertRaises(UserError):
            draft.action_print_gatepass()
        cancelled = self._make_picking(self.warehouse.in_type_id)
        cancelled.action_cancel()
        with self.assertRaises(UserError):
            cancelled.action_print_gatepass()

    def test_08_internal_transfer_blocked(self):
        """Verify internal transfers cannot issue a gate pass."""
        picking = self._make_picking(self.warehouse.int_type_id)
        with self.assertRaises(UserError):
            picking.action_print_gatepass()

    def test_09_copy_does_not_carry_gatepass(self):
        """Verify duplicating a transfer clears gate pass stamp fields."""
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        clone = picking.copy()
        self.assertFalse(clone.gatepass_no)
        self.assertEqual(clone.gatepass_print_count, 0)

    def test_10_lines_helper(self):
        """Verify _get_gatepass_lines outputs product, quantity, and UoM."""
        picking = self._make_picking(self.warehouse.in_type_id, qty=15.0)
        lines = picking._get_gatepass_lines()
        self.assertTrue(lines)
        self.assertEqual(lines[0]['product'], self.product.display_name)
        self.assertEqual(lines[0]['qty'], 15.0)
        self.assertTrue(lines[0]['uom'])

    def test_11_report_renders_with_number(self):
        """Verify rendered QWeb HTML includes gate pass number and title."""
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            picking.ids,
        )
        content = html.decode()
        self.assertIn(picking.gatepass_no, content)
        self.assertIn('GATE PASS - INWARD', content)

    def test_12_prints_without_document_layout(self):
        """Regression: the layout wizard must not replace the first print."""
        self.env.company.external_report_layout_id = False
        picking = self._make_picking(self.warehouse.in_type_id)
        action = picking.action_print_gatepass()
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(picking.gatepass_print_count, 1)
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            picking.ids,
        )
        self.assertNotIn('DUPLICATE', html.decode())

    def test_13_quantity_follows_decimal_accuracy(self):
        """Regression: quantities were always rounded to 2 decimals."""
        precision = self.env.ref('uom.decimal_product_uom')
        for digits, qty, expected in (
            (3, 12.345, '>12.345<'),
            (3, 10.0, '>10.000<'),
            (2, 1234.5, '>1,234.50<'),
        ):
            with self.subTest(digits=digits, qty=qty):
                precision.digits = digits
                picking = self._make_picking(self.warehouse.in_type_id, qty=qty)
                picking.action_print_gatepass()
                html, _fmt = self.env['ir.actions.report']._render_qweb_html(
                    'textile_gatepass.report_textile_gatepass',
                    picking.ids,
                )
                self.assertIn(expected, html.decode())

    def test_14_party_name_always_shows_company(self):
        """Regression: unnamed delivery addresses were printed as '-'."""
        company = self.env['res.partner'].create({'name': 'Mill Co', 'is_company': True})
        unnamed, named = self.env['res.partner'].create([
            {'parent_id': company.id, 'type': 'delivery', 'street': 'Dock 4'},
            {'parent_id': company.id, 'type': 'delivery', 'name': 'Warehouse 2'},
        ])
        for partner, expected in (
            (company, 'Mill Co'),
            (unnamed, 'Mill Co'),
            (named, 'Mill Co, Warehouse 2'),
            (self.partner, 'Gatepass Partner'),
        ):
            with self.subTest(expected=expected, partner=partner.id):
                picking = self._make_picking(self.warehouse.in_type_id)
                picking.partner_id = partner
                picking.action_print_gatepass()
                html, _fmt = self.env['ir.actions.report']._render_qweb_html(
                    'textile_gatepass.report_textile_gatepass',
                    picking.ids,
                )
                self.assertIn(f'<strong>{expected}</strong>', html.decode())

    def _party_label(self, picking):
        """Print gate pass and return matching recipient header labels."""
        picking.action_print_gatepass()
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            picking.ids,
        )
        content = html.decode()
        return [
            label for label in ('Customer', 'Supplier', 'Ship To')
            if re.search(rf'<th>\s*{label}\s*</th>', content)
        ]

    def test_15_party_label(self):
        """Regression: customer returns were labelled 'Supplier'."""
        receipt = self._make_picking(self.warehouse.in_type_id)
        self.assertEqual(self._party_label(receipt), ['Supplier'])

        delivery = self._make_picking(self.warehouse.out_type_id)
        self._validate(delivery)
        self.assertEqual(self._party_label(delivery), ['Ship To'])

        return_wizard = self.env['stock.return.picking'].with_context(
            active_ids=delivery.ids,
            active_id=delivery.id,
            active_model='stock.picking',
        ).create({})
        action = return_wizard.with_context(skip_quality_checks=True).action_create_returns_all()
        customer_return = self.env['stock.picking'].browse(action['res_id'])
        self.assertEqual(customer_return.picking_type_code, 'incoming')
        self.assertEqual(self._party_label(customer_return), ['Customer'])

    def test_16_hide_product_table_and_missing_sequence(self):
        """Verify is_enable_order_line toggle and missing sequence guard."""
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.is_enable_order_line = False
        picking.action_print_gatepass()
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            picking.ids,
        )
        self.assertNotIn('<th>Product</th>', html.decode())

        self.env['ir.sequence'].search([('code', '=', 'textile.gatepass')]).unlink()
        other = self._make_picking(self.warehouse.in_type_id)
        with self.assertRaises(UserError):
            other.action_print_gatepass()

    def test_17_move_line_lots_mixed_moves_and_stock_user(self):
        """Verify lot move lines, fallback moves, and stock user access."""
        lot_product = self.env['product.product'].create({
            'name': 'Lot Tracked Yarn',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
        })
        stock_user = new_test_user(
            self.env,
            login='gatepass_stock_user',
            groups='base.group_user,stock.group_stock_user',
        )
        picking = self.env['stock.picking'].create({
            'partner_id': self.partner.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.warehouse.in_type_id.default_location_src_id.id,
            'location_dest_id': self.warehouse.in_type_id.default_location_dest_id.id,
            'move_ids': [
                Command.create({
                    'product_id': lot_product.id,
                    'product_uom_qty': 10.0,
                    'location_id': self.warehouse.in_type_id.default_location_src_id.id,
                    'location_dest_id': self.warehouse.in_type_id.default_location_dest_id.id,
                }),
                Command.create({
                    'product_id': self.product.id,
                    'product_uom_qty': 5.0,
                    'location_id': self.warehouse.in_type_id.default_location_src_id.id,
                    'location_dest_id': self.warehouse.in_type_id.default_location_dest_id.id,
                }),
            ],
        })
        picking.with_context(skip_quality_checks=True).action_confirm()
        lot_move = picking.move_ids.filtered(lambda m: m.product_id == lot_product)
        lot_move.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': lot_move.id,
            'picking_id': picking.id,
            'product_id': lot_product.id,
            'product_uom_id': lot_product.uom_id.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'lot_name': 'GP-LOT-001',
            'quantity': 10.0,
            'picked': True,
            'company_id': self.env.company.id,
        })
        lines_by_product = {line['product']: line for line in picking._get_gatepass_lines()}
        self.assertEqual(len(lines_by_product), 2)
        self.assertEqual(lines_by_product[lot_product.display_name]['lot'], 'GP-LOT-001')
        self.assertEqual(lines_by_product[self.product.display_name]['lot'], '')
        fallback_rec = SimpleNamespace(product_id=self.product, _fields={})
        self.assertEqual(picking._gatepass_uom(fallback_rec), self.product.uom_id)

        action = picking.with_user(stock_user).action_print_gatepass()
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertTrue(picking.gatepass_no)

    def test_18_outward_fabric_specs_and_pending_qc_guard(self):
        """Verify outward fabric specs table and optional pending QC guard."""
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'is_textile_order': True,
            'order_line': [Command.create({
                'product_id': self.product.id,
                'product_uom_qty': 8.0,
                'textile_shade': 'Indigo',
                'textile_gsm': 180.0,
                'textile_width': 60.0,
            })],
        })
        so.action_confirm()
        delivery = so.picking_ids[:1]
        self._validate(delivery)
        delivery.action_print_gatepass()
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass',
            delivery.ids,
        )
        content = html.decode()
        self.assertIn('Indigo', content)
        self.assertIn('180', content)

        with patch.object(
            type(delivery),
            '_fields',
            dict(delivery._fields, quality_check_todo=fields.Integer()),
        ), patch.object(type(delivery), 'quality_check_todo', 1, create=True):
            with self.assertRaises(UserError):
                delivery.action_print_gatepass()
