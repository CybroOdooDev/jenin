# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileCapaCommon


@tagged('post_install', '-at_install')
class TestTextileQualityGates(TextileCapaCommon):
    """Auto-deviation on QC failures and blocking gates on MOs and outgoing deliveries."""

    def test_01_failed_quality_check_auto_raises_deviation_and_blocks_mo(self):
        team = self.env.ref('textile_quality.quality_team_main')
        self.env['textile.quality.point'].create({
            'title': 'Greige GSM Check',
            'team_id': team.id,
            'product_ids': [Command.set([self.greige.id])],
            'picking_type_ids': [Command.set([self.warehouse.manu_type_id.id])],
            'measure_on': 'operation',
            'test_type': 'measure',
            'norm': 180.0,
            'norm_unit': 'GSM',
            'tolerance_min': 175.0,
            'tolerance_max': 185.0,
        })
        mo = self.env['mrp.production'].create({
            'product_id': self.greige.id,
            'product_qty': 25.0,
            'uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })
        mo.action_confirm()
        qc = mo.quality_check_ids
        qc.measure = 195.0
        qc.with_user(self.operator).do_measure()
        self.assertEqual(qc.quality_state, 'fail')

        dev = qc.deviation_ids
        self.assertEqual(len(dev), 1)
        self.assertEqual(dev.production_id, mo)
        self.assertEqual(dev.product_id, self.greige)
        self.assertEqual(mo.open_deviation_count, 1)

        mo.qty_producing = 25.0
        with self.assertRaises(UserError):
            mo.button_mark_done()

        dev.with_user(self.qc_manager).action_investigate()
        self.close_capa(dev.capa_ids)
        with self.assertRaises(UserError):
            mo.button_mark_done()

        dev.with_user(self.qc_manager).disposition = 'release'
        dev.with_user(self.qc_manager).action_close()
        self.assertEqual(mo.open_deviation_count, 0)
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')

    def test_02_open_deviation_blocks_outgoing_delivery(self):
        lot = self.create_lot('OUT-LOT-01', product=self.greige)
        self.env['stock.quant']._update_available_quantity(
            self.greige, self.warehouse.lot_stock_id, 30.0, lot_id=lot
        )
        cust_loc = self.env.ref('stock.stock_location_customers')
        delivery = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.warehouse.lot_stock_id.id,
            'location_dest_id': cust_loc.id,
            'partner_id': self.customer.id,
            'move_ids': [Command.create({
                'product_id': self.greige.id,
                'product_uom_qty': 10.0,
                'uom_id': self.kg_uom.id,
                'location_id': self.warehouse.lot_stock_id.id,
                'location_dest_id': cust_loc.id,
            })],
        })
        delivery.action_confirm()
        delivery.action_assign()
        delivery.move_ids.write({'quantity': 10.0, 'picked': True})
        delivery.move_line_ids.write({'quantity': 10.0, 'picked': True})

        dev = self.create_deviation(
            stage='packaging',
            picking_id=delivery.id,
            product_id=self.greige.id,
            lot_id=lot.id,
            description='Roll edge crease on outgoing lot',
        )
        with self.assertRaises(UserError):
            delivery.button_validate()

        dev.with_user(self.qc_manager).action_investigate()
        self.close_capa(dev.capa_ids)
        dev.with_user(self.qc_manager).disposition = 'release'
        dev.with_user(self.qc_manager).action_close()

        delivery.button_validate()
        self.assertEqual(delivery.state, 'done')

    def test_03_raise_deviation_from_quality_alert_keeps_alert_resolvable(self):
        team = self.env.ref('textile_quality.quality_team_main')
        reason = self.env.ref('textile_quality.reason_shade_variation')
        alert = self.env['textile.quality.alert'].create({
            'title': 'Shade variation on dyed cones',
            'team_id': team.id,
            'reason_id': reason.id,
            'product_id': self.yarn.id,
            'partner_id': self.supplier.id,
            'description': 'Delta E > 2.5 on lot',
        })
        action = alert.action_raise_deviation()
        dev = self.env['textile.deviation'].browse(action['res_id'])
        self.assertEqual(dev.quality_alert_id, alert)
        self.assertEqual(dev.reason_id, reason)
        self.assertEqual(alert.deviation_count, 1)

        alert.action_mark_resolved()
        self.assertTrue(alert.stage_done)

    def test_04_optional_suite_integrations(self):
        if 'textile.dashboard' in self.env:
            self.create_deviation(description='Dashboard visibility deviation')
            data = self.env['textile.dashboard'].get_dashboard_data()
            self.assertTrue(data['installed']['deviation'])
            self.assertGreaterEqual(data['alerts']['open_deviations'], 1)

        if 'knitting.machine.break' in self.env:
            knit_wc = self.env['mrp.workcenter'].create({
                'name': 'Knit Machine Test',
                'is_knitting_machine': True,
                'company_id': self.company.id,
            })
            mo = self.env['mrp.production'].create({
                'product_id': self.greige.id,
                'product_qty': 10.0,
                'uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'knitting_machine_id': knit_wc.id,
                'picking_type_id': self.warehouse.manu_type_id.id,
            })
            reason = self.env['knitting.break.reason'].create({'name': 'Needle Break'})
            brk = self.env['knitting.machine.break'].create({
                'production_id': mo.id,
                'machine_id': knit_wc.id,
                'reason_id': reason.id,
            })
            self.assertTrue(brk.has_deviation_module)
            action = brk.action_raise_deviation()
            self.assertEqual(action['res_model'], 'textile.deviation')
            self.assertEqual(action['context']['default_stage'], 'knitting')

        if 'textile.dye.batch' in self.env:
            dye = self.env['product.template'].create({
                'name': 'Reactive Blue Dye',
                'is_material': True,
                'material_type': 'dyes_chemicals',
                'material_kind': 'dye',
                'type': 'consu',
                'uom_id': self.kg_uom.id,
            }).product_variant_id
            dyed_fabric = self.env['product.template'].create({
                'name': 'Dyed Navy Poplin',
                'is_material': True,
                'material_type': 'finished_fabric',
                'type': 'consu',
                'is_storable': True,
                'uom_id': self.kg_uom.id,
            }).product_variant_id
            shade = self.env['textile.shade'].create({'name': 'Test Navy', 'hex_code': '#1E3A5F'})
            recipe = self.env['textile.lab.recipe'].create({
                'shade_id': shade.id,
                'fabric_product_id': self.greige.id,
                'line_ids': [Command.create({'product_id': dye.id, 'basis': 'owf', 'amount': 2.0})],
            })
            recipe.with_user(self.env.ref('base.user_admin')).action_approve()
            batch = self.env['textile.dye.batch'].create({
                'recipe_id': recipe.id,
                'input_product_id': self.greige.id,
                'output_product_id': dyed_fabric.id,
                'weight': 50.0,
            })
            batch.action_confirm()
            batch.action_start()
            self.env['textile.dye.batch.correction'].create({
                'batch_id': batch.id,
                'correction_type': 'redye',
                'reason': 'Uneven shade patch',
            })
            redye_devs = self.env['textile.deviation'].search([
                ('source_model', '=', 'textile.dye.batch'),
                ('source_res_id', '=', batch.id),
            ])
            self.assertEqual(len(redye_devs), 1)
            self.assertEqual(redye_devs.stage, 'dyeing')

