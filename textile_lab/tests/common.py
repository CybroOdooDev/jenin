# -*- coding: utf-8 -*-
from odoo import Command
from odoo.tests import TransactionCase, new_test_user


class TextileLabCommon(TransactionCase):
    """Shared users, materials and helpers for the textile lab tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The tests must give the same result on a database that already has data. Its recipes would
        # show up as standards, and its own Delta E limit would change what passes.
        # Both changes are rolled back after the tests.
        cls.env['textile.lab.recipe'].search([('state', '=', 'approved')]).state = 'obsolete'
        cls.env['ir.config_parameter'].sudo().set_float('textile_lab.delta_e_threshold', 2.0)
        cls.lab_user = new_test_user(cls.env, login='tl_user', groups='textile_lab.group_textile_lab_user')
        cls.lab_manager = new_test_user(cls.env, login='tl_manager', groups='textile_lab.group_textile_lab_manager')
        cls.employee = new_test_user(cls.env, login='tl_employee', groups='base.group_user')
        cls.buyer = cls.env['res.partner'].create({'name': 'Test Buyer', 'is_customer': True})

        cls.kg = cls.env.ref('uom.product_uom_kgm')
        cls.fabric = cls._material('Test Greige Fabric', default_code='TGF')
        cls.other_fabric = cls._material('Test Other Fabric')
        cls.dye = cls._material('Test Red Dye', material_kind='dye')
        cls.salt = cls._material('Test Salt', material_kind='chemical')

        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id

    @classmethod
    def _material(cls, name, **values):
        return cls.env['product.product'].create(dict({
            'name': name, 'type': 'consu', 'is_storable': True, 'is_material': True,
            'uom_id': cls.kg.id,
        }, **values))

    @classmethod
    def _shade(cls, name='Test Red', hex_code='#C81E1E', **values):
        return cls.env['textile.shade'].create(dict({'name': name, 'hex_code': hex_code}, **values))

    @classmethod
    def _recipe(cls, shade, fabric=None, approve=True, **values):
        """Recipe with 2 % dye on fabric weight and 50 g/l salt."""
        recipe = cls.env['textile.lab.recipe'].create(dict({
            'shade_id': shade.id,
            'fabric_product_id': (fabric or cls.fabric).id,
            'liquor_ratio': 8.0,
            'line_ids': [
                Command.create({'product_id': cls.dye.id, 'basis': 'owf', 'amount': 2.0}),
                Command.create({'product_id': cls.salt.id, 'basis': 'gpl', 'amount': 50.0}),
            ],
        }, **values))
        if approve:
            recipe.action_approve()
        return recipe

    def _add_stock(self, product, quantity, lot=None):
        self.env['stock.quant']._update_available_quantity(product, self.stock, quantity, lot_id=lot)

    def _on_hand(self, product):
        product.invalidate_recordset(['qty_available'])
        return product.with_context(location=self.stock.id).qty_available
