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
"""Unit tests for textile quality actions, constraints, and computes."""

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTextileQualityActions(TransactionCase):
    """Verify remaining public actions, constraints, and compute methods."""

    @classmethod
    def setUpClass(cls):
        """Set up shared warehouse, partner, products, and teams for tests."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)],
            limit=1,
        )
        cls.supplier_loc = cls.env.ref('stock.stock_location_suppliers')
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.team_main = cls.env.ref('textile_quality.quality_team_main')
        cls.team_lab = cls.env.ref('textile_quality.quality_team_lab')

        cls.supplier = cls.env['res.partner'].create({
            'name': 'Actions Test Supplier',
            'is_vendors': True,
        })
        cls.yarn = cls.env['product.template'].create({
            'name': 'Actions Test Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.fabric = cls.env['product.template'].create({
            'name': 'Actions Test Lot Fabric',
            'is_material': True,
            'material_type': 'finished_fabric',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

    def test_01_team_dashboard_actions_and_point_action(self):
        """Verify team dashboard window actions and point check smart button."""
        point = self.env['textile.quality.point'].create({
            'title': 'Team Action Point',
            'team_id': self.team_main.id,
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
        })
        self.env['textile.quality.check'].create({
            'title': 'Point Linked Check',
            'point_id': point.id,
            'team_id': self.team_main.id,
            'product_id': self.yarn.id,
        })
        self.assertEqual(point.check_count, 1)

        todo_action = self.team_main.action_view_checks_todo()
        self.assertEqual(todo_action['res_model'], 'textile.quality.check')
        self.assertIn(('team_id', '=', self.team_main.id), todo_action['domain'])
        self.assertIn(('quality_state', '=', 'none'), todo_action['domain'])
        self.assertEqual(todo_action['context'], {'default_team_id': self.team_main.id})

        all_checks_action = self.team_main.action_view_checks()
        self.assertEqual(all_checks_action['domain'], [('team_id', '=', self.team_main.id)])

        alerts_action = self.team_main.action_view_alerts_open()
        self.assertEqual(alerts_action['res_model'], 'textile.quality.alert')
        self.assertIn(('team_id', '=', self.team_main.id), alerts_action['domain'])
        self.assertIn(('stage_id.done', '=', False), alerts_action['domain'])

        points_action = self.team_main.action_view_points()
        self.assertEqual(points_action['res_model'], 'textile.quality.point')
        self.assertEqual(points_action['domain'], [('team_id', '=', self.team_main.id)])

        point_checks_action = point.action_view_checks()
        self.assertEqual(point_checks_action['res_model'], 'textile.quality.check')
        self.assertEqual(point_checks_action['domain'], [('point_id', '=', point.id)])
        self.assertEqual(point_checks_action['context'], {'default_point_id': point.id})

    def test_02_point_constraints_onchange_and_matching_edge_cases(self):
        """Verify point constraints, apply_on onchange, and product matching."""
        Point = self.env['textile.quality.point']
        base_vals = {
            'title': 'Constraint Check Point',
            'team_id': self.team_main.id,
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
        }
        with self.assertRaises(ValidationError):
            Point.create(dict(base_vals, control_frequency='random', random_percentage=0.0))
        with self.assertRaises(ValidationError):
            Point.create(dict(base_vals, control_frequency='random', random_percentage=105.0))
        with self.assertRaises(ValidationError):
            Point.create(dict(base_vals, control_frequency='periodic', periodic_frequency=0))
        with self.assertRaises(ValidationError):
            Point.create(dict(base_vals, test_type='measure', tolerance_min=50.0, tolerance_max=40.0))

        point = Point.create(dict(
            base_vals,
            apply_on='product',
            product_ids=[Command.set([self.yarn.id])],
        ))
        self.assertFalse(point._product_matches(False))
        point.apply_on = 'category'
        point._onchange_apply_on()
        self.assertFalse(point.product_ids)
        self.assertTrue(point._product_matches(self.yarn))

        point.apply_on = 'product'
        point._onchange_apply_on()
        self.assertTrue(point._product_matches(self.yarn))

        empty_checks = Point._generate_checks_for_moves(
            {'picking_id': False},
            self.env['stock.move'],
            False,
            self.company,
        )
        self.assertFalse(empty_checks)

    def test_03_check_computes_non_measure_guard_and_alerts(self):
        """Verify check computes, non-measure do_measure guard, and alerts."""
        point = self.env['textile.quality.point'].create({
            'title': 'Lab Tolerance Point',
            'team_id': self.team_lab.id,
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'measure',
            'norm': 150.0,
            'norm_unit': 'GSM',
            'tolerance_min': 145.0,
            'tolerance_max': 155.0,
            'note': '<p>Check sample GSM</p>',
        })
        check = self.env['textile.quality.check'].create({
            'title': 'Initial PassFail Check',
            'team_id': self.team_main.id,
            'product_id': self.yarn.id,
            'test_type': 'passfail',
            'qty_tested': 12.0,
        })
        with self.assertRaises(UserError):
            check.do_measure()

        self.assertEqual(check.qty_line, 12.0)
        self.assertEqual(check.qty_to_test, 12.0)
        self.assertEqual((check.qty_passed, check.qty_failed), (0.0, 0.0))
        self.assertEqual(check.uom_id, self.kg_uom)
        self.assertFalse(check.allowed_product_ids)
        self.assertFalse(check.hide_picking_id)
        self.assertFalse(check.hide_production_id)

        check.point_id = point
        self.assertEqual(check.title, point.title)
        self.assertEqual(check.team_id, self.team_lab)
        self.assertEqual(check.measure_on, 'operation')
        self.assertEqual(check.test_type, 'measure')
        self.assertEqual(check.note, point.note)

        check.measure = 170.0
        self.assertTrue(check.warning_message)
        check.do_measure()
        self.assertEqual(check.quality_state, 'fail')
        self.assertEqual((check.qty_passed, check.qty_failed), (0.0, 12.0))

        check.do_reset_to_todo()
        check.measure = 150.0
        self.assertFalse(check.warning_message)
        check.do_measure()
        self.assertEqual(check.quality_state, 'pass')
        self.assertEqual((check.qty_passed, check.qty_failed), (12.0, 0.0))

        alert_act_1 = check.action_create_alert()
        alert_1 = self.env['textile.quality.alert'].browse(alert_act_1['res_id'])
        self.assertEqual(check.alert_count, 1)
        view_1 = check.action_view_alerts()
        self.assertEqual(view_1['res_id'], alert_1.id)

        check.action_create_alert()
        self.assertEqual(check.alert_count, 2)
        view_2 = check.action_view_alerts()
        self.assertEqual(view_2['domain'], [('check_id', '=', check.id)])
        self.assertFalse(view_2['res_id'])

        empty_stats = self.env['textile.quality.check']._compute_origin_stats(
            self.env['stock.picking'],
            'picking_id',
        )
        self.assertEqual(empty_stats, {})

    def test_04_alert_assign_to_me_and_reopen_clears_date_close(self):
        """Verify assigning alerts to current user and clearing date_close."""
        other_user = new_test_user(
            self.env,
            login='qc_alert_other_user',
            groups='base.group_user,textile_quality.group_textile_qc_inspector',
        )
        new_stage = self.env.ref('textile_quality.quality_alert_stage_new')
        alert = self.env['textile.quality.alert'].create({
            'title': 'Reassign & Reopen Alert',
            'team_id': self.team_main.id,
            'user_id': other_user.id,
            'stage_id': new_stage.id,
        })
        alert.action_assign_to_me()
        self.assertEqual(alert.user_id, self.env.user)
        self.assertTrue(alert.date_assign)

        alert.action_mark_resolved()
        self.assertTrue(alert.stage_done)
        self.assertTrue(alert.date_close)

        alert.write({'stage_id': new_stage.id})
        self.assertFalse(alert.stage_done)
        self.assertFalse(alert.date_close)

    def test_05_picking_and_mrp_action_view_and_create_alert(self):
        """Verify smart buttons and edge gates on pickings and MOs."""
        self.env['textile.quality.point'].create([
            {
                'title': 'Picking Action QCP',
                'team_id': self.team_main.id,
                'product_ids': [Command.set([self.fabric.id])],
                'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
                'measure_on': 'move_line',
                'test_type': 'passfail',
            },
            {
                'title': 'MO Action QCP',
                'team_id': self.team_main.id,
                'product_ids': [Command.set([self.yarn.id])],
                'picking_type_ids': [Command.set([self.warehouse.manu_type_id.id])],
                'measure_on': 'operation',
                'test_type': 'passfail',
            },
        ])

        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'partner_id': self.supplier.id,
            'move_ids': [Command.create({
                'product_id': self.fabric.id,
                'product_uom_qty': 10.0,
                'product_uom': self.kg_uom.id,
                'location_id': self.supplier_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        pick_check = picking.quality_check_ids
        self.assertEqual(len(pick_check), 1)
        self.assertEqual(pick_check.allowed_product_ids, self.fabric)
        self.assertFalse(pick_check.hide_picking_id)
        self.assertTrue(pick_check.hide_production_id)

        move = picking.move_ids
        move.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': move.id,
            'picking_id': picking.id,
            'product_id': self.fabric.id,
            'product_uom_id': self.kg_uom.id,
            'location_id': self.supplier_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'lot_name': 'TEXT-LOT-10',
            'quantity': 10.0,
            'picked': True,
            'company_id': self.company.id,
        })
        open_pick_act = picking.action_open_quality_check()
        self.assertTrue(pick_check.move_line_id)
        self.assertTrue(pick_check.show_lot_text)
        self.assertEqual(pick_check.qty_line, pick_check.move_line_id.quantity)
        self.assertEqual(picking._quality_blocking_checks(pick_check), pick_check)
        self.assertEqual(open_pick_act['res_id'], pick_check.id)
        view_pick_act = picking.action_view_quality_checks()
        self.assertEqual(view_pick_act['res_id'], pick_check.id)

        pick_alert_1 = self.env['textile.quality.alert'].browse(
            picking.action_create_quality_alert()['res_id'],
        )
        self.assertEqual(picking.action_view_quality_alerts()['res_id'], pick_alert_1.id)
        picking.action_create_quality_alert()
        self.assertEqual(picking.quality_alert_count, 2)
        self.assertFalse(picking.action_view_quality_alerts()['res_id'])

        pick_check.do_pass()
        picking.move_ids.write({'quantity': 10.0, 'picked': True})
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        picking._create_quality_checks()

        mo = self.env['mrp.production'].create({
            'product_id': self.yarn.id,
            'product_qty': 15.0,
            'product_uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })
        mo.action_confirm()
        mo_check = mo.quality_check_ids
        self.assertEqual(len(mo_check), 1)
        self.assertTrue(mo_check.hide_picking_id)
        self.assertFalse(mo_check.hide_production_id)
        self.assertIn(self.yarn, mo_check.allowed_product_ids)

        self.assertEqual(mo.action_open_quality_check()['res_id'], mo_check.id)
        self.assertEqual(mo.action_view_quality_checks()['res_id'], mo_check.id)

        mo_alert_1 = self.env['textile.quality.alert'].browse(
            mo.action_create_quality_alert()['res_id'],
        )
        self.assertEqual(mo_alert_1.production_id, mo)
        self.assertEqual(mo.action_view_quality_alerts()['res_id'], mo_alert_1.id)
        mo.action_create_quality_alert()
        self.assertEqual(mo.quality_alert_count, 2)
        self.assertFalse(mo.action_view_quality_alerts()['res_id'])

        mo_check.do_pass()
        mo.qty_producing = 15.0
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')
        mo._create_quality_checks()

    def test_06_create_does_not_mutate_caller_vals(self):
        """Verify create() preserves caller dictionaries unmodified."""
        point_vals = {
            'title': 'Immutable Point Dict',
            'team_id': self.team_main.id,
            'picking_type_ids': [Command.set([self.warehouse.in_type_id.id])],
        }
        check_vals = {
            'name': 'New',
            'title': 'Immutable Check Dict',
            'team_id': self.team_main.id,
        }
        alert_vals = {
            'name': 'New',
            'title': 'Immutable Alert Dict',
            'team_id': self.team_main.id,
        }
        point_snapshot = dict(point_vals)
        check_snapshot = dict(check_vals)
        alert_snapshot = dict(alert_vals)

        point = self.env['textile.quality.point'].create([point_vals])
        check = self.env['textile.quality.check'].create([check_vals])
        alert = self.env['textile.quality.alert'].create([alert_vals])

        self.assertNotEqual(point.name, 'New')
        self.assertNotEqual(check.name, 'New')
        self.assertNotEqual(alert.name, 'New')
        self.assertEqual(point_vals, point_snapshot)
        self.assertEqual(check_vals, check_snapshot)
        self.assertEqual(alert_vals, alert_snapshot)
