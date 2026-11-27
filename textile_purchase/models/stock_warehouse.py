# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    material_qc_location_id = fields.Many2one(
        'stock.location',
        string='Quality Check Centre',
        check_company=True,
        help='Quarantine internal location where purchased materials arrive for quality inspection.',
    )
    material_qc_in_type_id = fields.Many2one(
        'stock.picking.type',
        string='Material Receipt (QC)',
        check_company=True,
        help='Incoming operation type receiving purchased materials into the Quality Check Centre.',
    )
    material_qc_transfer_type_id = fields.Many2one(
        'stock.picking.type',
        string='QC Pass to Inventory Type',
        check_company=True,
        help='Internal operation type moving QC-passed materials from Quality Check Centre to Inventory.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        warehouses = super().create(vals_list)
        warehouses._ensure_material_qc_setup()
        return warehouses

    def _ensure_material_qc_setup(self):
        """Create or link the Quality Check Centre location and QC picking types per warehouse."""
        Location = self.env['stock.location'].sudo()
        PickingType = self.env['stock.picking.type'].sudo()
        Sequence = self.env['ir.sequence'].sudo()
        supplier_loc = self.env.ref('stock.stock_location_suppliers')

        for warehouse in self:
            company = warehouse.company_id
            wh_code = (warehouse.code or 'WH').replace(' ', '').upper()

            qc_location = warehouse.material_qc_location_id
            if not qc_location:
                qc_location = Location.with_context(active_test=False).search([
                    ('location_id', '=', warehouse.view_location_id.id),
                    ('usage', '=', 'internal'),
                    ('name', '=', 'Quality Check Centre'),
                    ('company_id', '=', company.id),
                ], limit=1)
                if not qc_location:
                    qc_location = Location.create({
                        'name': 'Quality Check Centre',
                        'usage': 'internal',
                        'location_id': warehouse.view_location_id.id,
                        'company_id': company.id,
                        'replenish_location': False,
                    })
                elif not qc_location.active:
                    qc_location.active = True
                warehouse.material_qc_location_id = qc_location

            if not warehouse.material_qc_in_type_id:
                in_type = PickingType.with_context(active_test=False).search([
                    ('warehouse_id', '=', warehouse.id),
                    ('code', '=', 'incoming'),
                    ('default_location_dest_id', '=', qc_location.id),
                    ('company_id', '=', company.id),
                ], limit=1)
                if not in_type:
                    seq_prefix = f"{wh_code}/MQC-IN/"
                    in_seq = Sequence.create({
                        'name': _("%s Material Receipt (QC)", warehouse.name),
                        'prefix': seq_prefix,
                        'padding': 5,
                        'company_id': company.id,
                    })
                    in_type = PickingType.create({
                        'name': _('Material Receipts (QC)'),
                        'code': 'incoming',
                        'sequence_id': in_seq.id,
                        'warehouse_id': warehouse.id,
                        'company_id': company.id,
                        'default_location_src_id': supplier_loc.id,
                        'default_location_dest_id': qc_location.id,
                        'return_picking_type_id': warehouse.out_type_id.id or False,
                        'use_create_lots': True,
                        'use_existing_lots': False,
                    })
                elif not in_type.active:
                    in_type.active = True
                warehouse.material_qc_in_type_id = in_type

            if not warehouse.material_qc_transfer_type_id:
                pass_type = PickingType.with_context(active_test=False).search([
                    ('warehouse_id', '=', warehouse.id),
                    ('code', '=', 'internal'),
                    ('default_location_src_id', '=', qc_location.id),
                    ('default_location_dest_id', '=', warehouse.lot_stock_id.id),
                    ('company_id', '=', company.id),
                ], limit=1)
                if not pass_type:
                    seq_prefix = f"{wh_code}/MQC-INV/"
                    pass_seq = Sequence.create({
                        'name': _("%s QC Pass to Inventory", warehouse.name),
                        'prefix': seq_prefix,
                        'padding': 5,
                        'company_id': company.id,
                    })
                    pass_type = PickingType.create({
                        'name': _('QC Pass to Inventory'),
                        'code': 'internal',
                        'sequence_id': pass_seq.id,
                        'warehouse_id': warehouse.id,
                        'company_id': company.id,
                        'default_location_src_id': qc_location.id,
                        'default_location_dest_id': warehouse.lot_stock_id.id,
                        'use_create_lots': False,
                        'use_existing_lots': True,
                    })
                elif not pass_type.active:
                    pass_type.active = True
                warehouse.material_qc_transfer_type_id = pass_type

