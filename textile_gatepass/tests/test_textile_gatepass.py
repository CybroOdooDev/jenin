# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTextileGatepass(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Gatepass Partner',
            'street': '12 Mill Road',
            'city': 'Tiruppur',
            'zip': '641601',
        })
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.product = cls.env['product.product'].create({
            'name': 'Gatepass Poplin',
            'type': 'consu',
        })

    # -- helpers -------------------------------------------------------
    def _make_picking(self, picking_type, qty=15.0, confirm=True):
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
        picking = picking.with_context(
            skip_quality_checks=True, skip_immediate=True, skip_backorder=True)
        picking.move_ids.quantity = picking.move_ids.product_uom_qty
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    # -- tests ---------------------------------------------------------
    def test_01_vehicle_no_comes_from_textile_purchase(self):
        """Regression: gate pass must not redefine vehicle_no."""
        field = self.env['stock.picking']._fields['vehicle_no']
        self.assertEqual(field.string, 'Vehicle No.')

    def test_02_outward_blocked_until_validated(self):
        picking = self._make_picking(self.warehouse.out_type_id)
        with self.assertRaises(UserError):
            picking.action_print_gatepass()
        self.assertFalse(picking.gatepass_no)

    def test_03_outward_after_done_gets_number(self):
        picking = self._make_picking(self.warehouse.out_type_id)
        self._validate(picking)
        action = picking.action_print_gatepass()
        self.assertEqual(action['report_name'], 'textile_gatepass.report_textile_gatepass')
        self.assertTrue(picking.gatepass_no.startswith('GP/'))
        self.assertTrue(picking.gatepass_datetime)
        self.assertEqual(picking.gatepass_print_count, 1)

    def test_04_inward_can_print_before_validation(self):
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        self.assertTrue(picking.gatepass_no)

    def test_05_reprint_keeps_number_and_date(self):
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        number, stamp = picking.gatepass_no, picking.gatepass_datetime
        picking.action_print_gatepass()
        self.assertEqual(picking.gatepass_no, number)
        self.assertEqual(picking.gatepass_datetime, stamp)
        self.assertEqual(picking.gatepass_print_count, 2)

    def test_06_numbers_are_sequential_and_unique(self):
        first = self._make_picking(self.warehouse.in_type_id)
        second = self._make_picking(self.warehouse.in_type_id)
        first.action_print_gatepass()
        second.action_print_gatepass()
        self.assertNotEqual(first.gatepass_no, second.gatepass_no)

    def test_07_draft_and_cancelled_blocked(self):
        draft = self._make_picking(self.warehouse.in_type_id, confirm=False)
        with self.assertRaises(UserError):
            draft.action_print_gatepass()
        cancelled = self._make_picking(self.warehouse.in_type_id)
        cancelled.action_cancel()
        with self.assertRaises(UserError):
            cancelled.action_print_gatepass()

    def test_08_internal_transfer_blocked(self):
        picking = self._make_picking(self.warehouse.int_type_id)
        with self.assertRaises(UserError):
            picking.action_print_gatepass()

    def test_09_copy_does_not_carry_gatepass(self):
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        clone = picking.copy()
        self.assertFalse(clone.gatepass_no)
        self.assertEqual(clone.gatepass_print_count, 0)

    def test_10_lines_helper(self):
        picking = self._make_picking(self.warehouse.in_type_id, qty=15.0)
        lines = picking._get_gatepass_lines()
        self.assertTrue(lines)
        self.assertEqual(lines[0]['product'], self.product.display_name)
        self.assertEqual(lines[0]['qty'], 15.0)
        self.assertTrue(lines[0]['uom'])

    def test_11_report_renders_with_number(self):
        picking = self._make_picking(self.warehouse.in_type_id)
        picking.action_print_gatepass()
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'textile_gatepass.report_textile_gatepass', picking.ids)
        content = html.decode()
        self.assertIn(picking.gatepass_no, content)
        self.assertIn('GATE PASS - INWARD', content)
