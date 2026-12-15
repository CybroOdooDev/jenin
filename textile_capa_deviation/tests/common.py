# -*- coding: utf-8 -*-
from odoo import Command, fields
from odoo.tests.common import TransactionCase


class TextileCapaCommon(TransactionCase):
    """Shared fixtures and helpers for Textile CAPA & Deviation tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1
        )
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')

        cls.operator = cls.env['res.users'].create({
            'name': 'Textile QC Operator',
            'login': 'textile_capa_operator',
            'email': 'capa_op@example.com',
            'group_ids': [Command.set([
                cls.env.ref('textile_base.group_textile_operator').id,
                cls.env.ref('textile_quality.group_textile_qc_inspector').id,
            ])],
        })
        cls.qc_manager = cls.env['res.users'].create({
            'name': 'Textile QC Manager',
            'login': 'textile_capa_qc_manager',
            'email': 'capa_mgr@example.com',
            'group_ids': [Command.set([
                cls.env.ref('textile_base.group_textile_operator').id,
                cls.env.ref('textile_quality.group_textile_qc_manager').id,
            ])],
        })

        cls.supplier = cls.env['res.partner'].create({
            'name': 'Capa Test Spinning Mill',
            'is_vendors': True,
        })
        cls.customer = cls.env['res.partner'].create({
            'name': 'Capa Test Garment Buyer',
            'is_customer': True,
        })

        cls.yarn = cls.env['product.template'].create({
            'name': 'CAPA Combed Cotton Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.greige = cls.env['product.template'].create({
            'name': 'CAPA Greige Single Jersey',
            'is_material': True,
            'material_type': 'greige_fabric',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id

        cls.workcenter = cls.env['mrp.workcenter'].create({
            'name': 'CAPA Circular Knitting Machine 1',
            'company_id': cls.company.id,
        })

        cls.rejected_location = cls.env['stock.location'].create({
            'name': 'Textile Rejected Quarantine',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.company.textile_rejected_location_id = cls.rejected_location

    def create_lot(self, name='LOT-CAPA-01', product=None):
        product = product or self.yarn
        return self.env['stock.lot'].create({
            'name': name,
            'product_id': product.id,
            'company_id': self.company.id,
        })

    def create_deviation(self, user=None, **kwargs):
        user = user or self.operator
        vals = {
            'stage': 'qc',
            'classification': 'major',
            'product_id': self.yarn.id,
            'description': 'Moisture content out of specification',
            'immediate_action': 'Segregated cones for review',
        }
        vals.update(kwargs)
        return self.env['textile.deviation'].with_user(user).create(vals)

    def investigated(self, **kwargs):
        dev = self.create_deviation(**kwargs)
        dev.with_user(self.qc_manager).action_investigate()
        return dev

    def close_capa(self, capa, root_cause='Worn tensioner', action_plan='Replace tensioner and recalibrate'):
        capa = capa.with_user(self.qc_manager)
        if not capa.root_cause:
            capa.root_cause = root_cause
        if not capa.preventive_managed and not capa.action_plan:
            capa.action_plan = action_plan
        if capa.status == 'open':
            capa.action_start()
        if capa.status == 'in_progress':
            capa.effectiveness_conclusion = 'Verified effective on next batch'
            capa.action_verify()
        if capa.status == 'verified':
            capa.action_close()
        return capa

