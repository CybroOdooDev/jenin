from odoo import Command
from odoo.tests.common import TransactionCase


class TextileWasteCommon(TransactionCase):
    """Shared fixtures for Textile Waste Management tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1,
        )
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.operator = cls.env['res.users'].create({
            'name': 'Waste Operator',
            'login': 'textile_waste_operator',
            'email': 'waste_op@example.com',
            'group_ids': [Command.set([
                cls.env.ref('textile_base.group_textile_operator').id,
            ])],
        })
        cls.supervisor = cls.env['res.users'].create({
            'name': 'Waste Supervisor',
            'login': 'textile_waste_supervisor',
            'email': 'waste_sup@example.com',
            'group_ids': [Command.set([
                cls.env.ref('textile_base.group_textile_supervisor').id,
            ])],
        })

        cls.waste_location = cls.env['stock.location'].create({
            'name': 'Textile Waste Store',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.company.textile_waste_location_id = cls.waste_location

        cls.soft_waste = cls.env['product.template'].create({
            'name': 'Soft Cotton Waste',
            'is_material': True,
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.yarn = cls.env['product.template'].create({
            'name': 'Waste Test Combed Yarn',
            'is_material': True,
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.buyer = cls.env['res.partner'].create({
            'name': 'Eco Cotton Recyclers',
            'is_customer': True,
        })
