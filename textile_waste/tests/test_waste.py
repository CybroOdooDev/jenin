from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import TextileWasteCommon


@tagged('post_install', '-at_install')
class TestTextileWaste(TextileWasteCommon):
    """Waste numbering, stock store/scrap moves, handling lifecycle, and suite hooks."""

    def test_01_process_waste_received_into_waste_store_and_handled(self):
        reason = self.env.ref('textile_waste.waste_reason_yarn_break')
        waste = self.env['textile.waste'].with_user(self.operator).create({
            'stage': 'spinning',
            'reason_id': reason.id,
            'waste_type': 'usable',
            'product_id': self.soft_waste.id,
            'quantity': 12.5,
        })
        self.assertTrue(waste.name.startswith('WST/'))
        self.assertEqual(waste.dest_location_id, self.waste_location)

        waste.action_confirm()
        self.assertEqual(waste.state, 'confirmed')
        self.assertEqual(waste.stock_move_id.state, 'done')
        qty_in_store = self.env['stock.quant']._get_available_quantity(
            self.soft_waste, self.waste_location,
        )
        self.assertEqual(qty_in_store, 12.5)

        with self.assertRaises(UserError):
            waste.action_mark_handled()

        waste.write({
            'handling_method': 'sell',
            'handling_partner_id': self.buyer.id,
            'handling_reference': 'SO-SCRAP-001',
            'recovered_amount': 850.0,
        })
        waste.action_mark_handled()
        self.assertEqual(waste.state, 'handled')
        self.assertEqual(waste.handled_by, self.operator)

        with self.assertRaises(UserError):
            waste.unlink()

    def test_02_disposal_waste_scraps_internal_stock_and_links_mo(self):
        lot = self.env['stock.lot'].create({
            'name': 'WST-LOT-01',
            'product_id': self.yarn.id,
            'company_id': self.company.id,
        })
        self.env['stock.quant']._update_available_quantity(
            self.yarn, self.warehouse.lot_stock_id, 40.0, lot_id=lot,
        )
        mo = self.env['mrp.production'].create({
            'product_id': self.soft_waste.id,
            'product_qty': 10.0,
            'uom_id': self.kg_uom.id,
            'picking_type_id': self.warehouse.manu_type_id.id,
        })

        waste = self.env['textile.waste'].with_user(self.supervisor).create({
            'stage': 'qc',
            'waste_type': 'disposal',
            'stock_mode': 'scrap',
            'production_id': mo.id,
            'product_id': self.yarn.id,
            'lot_id': lot.id,
            'source_location_id': self.warehouse.lot_stock_id.id,
            'quantity': 15.0,
        })
        waste.action_confirm()
        self.assertEqual(waste.scrap_move_id.state, 'done')
        self.assertTrue(waste.scrap_move_id.is_scrap)
        self.assertEqual(waste.scrap_move_id.production_id, mo)
        self.assertEqual(mo.waste_count, 1)
        self.assertEqual(mo.waste_qty_total, 15.0)
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.yarn, self.warehouse.lot_stock_id, lot_id=lot,
            ),
            25.0,
        )

    def test_03_insufficient_stock_validation_and_scrap_from_store(self):
        with self.assertRaises(ValidationError):
            self.env['textile.waste'].create({
                'product_id': self.soft_waste.id,
                'quantity': 0.0,
            })

        shortage = self.env['textile.waste'].create({
            'waste_type': 'disposal',
            'stock_mode': 'scrap',
            'product_id': self.soft_waste.id,
            'source_location_id': self.warehouse.lot_stock_id.id,
            'quantity': 999.0,
        })
        with self.assertRaises(UserError):
            shortage.action_confirm()

        stored = self.env['textile.waste'].create({
            'waste_type': 'saleable',
            'stock_mode': 'store',
            'product_id': self.soft_waste.id,
            'quantity': 5.0,
        })
        stored.action_confirm()
        stored.action_scrap_from_store()
        self.assertEqual(stored.state, 'handled')
        self.assertEqual(stored.handling_method, 'scrap_writeoff')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.soft_waste, self.waste_location,
            ),
            0.0,
        )

    def test_04_record_only_and_cancel_reset_flow(self):
        waste = self.env['textile.waste'].create({
            'stock_mode': 'none',
            'product_id': self.soft_waste.id,
            'quantity': 3.0,
        })
        waste.action_cancel()
        self.assertEqual(waste.state, 'cancelled')
        waste.action_reset_to_draft()
        self.assertEqual(waste.state, 'draft')
        waste.action_confirm()
        self.assertFalse(waste.stock_move_id)
        waste.handling_method = 'reuse'
        waste.action_mark_handled()
        self.assertEqual(waste.state, 'handled')

    def test_05_optional_suite_integrations(self):
        if 'knitting.production.log' in self.env:
            knit_wc = self.env['mrp.workcenter'].create({
                'name': 'Waste Knit Machine',
                'is_knitting_machine': True,
                'company_id': self.company.id,
            })
            emp = self.env['hr.employee'].create({'name': 'Waste Knit Operator'})
            mo = self.env['mrp.production'].create({
                'product_id': self.soft_waste.id,
                'product_qty': 20.0,
                'uom_id': self.kg_uom.id,
                'production_type': 'knitting',
                'knitting_machine_id': knit_wc.id,
                'picking_type_id': self.warehouse.manu_type_id.id,
            })
            log = self.env['knitting.production.log'].create({
                'production_id': mo.id,
                'machine_id': knit_wc.id,
                'operator_id': emp.id,
                'produced_qty': 18.0,
                'waste_qty': 2.0,
            })
            log.action_stop()
            linked = self.env['textile.waste'].search([
                ('source_model', '=', 'knitting.production.log'),
                ('source_res_id', '=', log.id),
            ])
            self.assertEqual(len(linked), 1)
            self.assertEqual((linked.stage, linked.quantity, linked.state), ('knitting', 2.0, 'draft'))

        if 'textile.deviation' in self.env:
            dev = self.env['textile.deviation'].create({
                'stage': 'qc',
                'classification': 'major',
                'product_id': self.soft_waste.id,
                'description': 'Contaminated batch',
            })
            self.assertTrue(dev.has_waste_module)
            action = dev.action_record_waste()
            self.assertEqual(action['res_model'], 'textile.waste')
            self.assertEqual(action['context']['default_source_model'], 'textile.deviation')
