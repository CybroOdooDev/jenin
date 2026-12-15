# -*- coding: utf-8 -*-
from odoo import Command, fields, models


class StockLot(models.Model):
    """Track Textile deviation quality status and rejected lot segregation."""

    _inherit = 'stock.lot'

    textile_lot_status = fields.Selection(
        selection=[
            ('approved', 'Approved'),
            ('hold', 'On Hold'),
            ('rejected', 'Rejected'),
        ],
        string='Quality Status',
        default='approved',
        copy=False,
        tracking=True,
        help='Quality disposition status controlled by Textile Deviations.',
    )

    def action_approve_lot(self):
        """Mark lot as Approved following Deviation release."""
        self.write({'textile_lot_status': 'approved'})

    def action_hold_lot(self):
        """Place lot On Hold while a Deviation is under investigation."""
        self.write({'textile_lot_status': 'hold'})

    def action_reject_lot(self):
        """Mark lot as Rejected following Deviation rejection."""
        self.write({'textile_lot_status': 'rejected'})

    def _textile_create_disposition_transfer(self, dest_location, origin=False):
        """Move available internal stock of this lot into ``dest_location``."""
        self.ensure_one()
        if not dest_location:
            return self.env['stock.picking']
        company = self.company_id or dest_location.company_id or self.env.company
        internal_type = self.env['stock.picking.type'].with_context(active_test=False).search([
            ('code', '=', 'internal'),
            ('company_id', '=', company.id),
        ], order='active desc, id', limit=1)
        if not internal_type:
            return self.env['stock.picking']

        Quant = self.env['stock.quant']
        quants = Quant.search([
            ('lot_id', '=', self.id),
            ('location_id.usage', '=', 'internal'),
            ('location_id', '!=', dest_location.id),
            ('quantity', '>', 0),
        ])
        qty_by_location = {}
        for quant in quants:
            loc = quant.location_id
            if loc in qty_by_location:
                continue
            avail = Quant._get_available_quantity(
                self.product_id, loc, lot_id=self, strict=True
            )
            if self.product_id.uom_id.compare(avail, 0.0) > 0:
                qty_by_location[loc] = avail

        created_pickings = self.env['stock.picking']
        for src_loc, qty in qty_by_location.items():
            picking = self.env['stock.picking'].create({
                'picking_type_id': internal_type.id,
                'location_id': src_loc.id,
                'location_dest_id': dest_location.id,
                'origin': origin or self.env._('Deviation Rejection: %s', self.name),
                'company_id': company.id,
                'move_ids': [Command.create({
                    'product_id': self.product_id.id,
                    'product_uom_qty': qty,
                    'uom_id': self.product_id.uom_id.id,
                    'location_id': src_loc.id,
                    'location_dest_id': dest_location.id,
                    'company_id': company.id,
                })],
            })
            picking.with_context(skip_quality_checks=True).action_confirm()
            move = picking.move_ids[:1]
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': self.product_id.id,
                'uom_id': self.product_id.uom_id.id,
                'location_id': src_loc.id,
                'location_dest_id': dest_location.id,
                'lot_id': self.id,
                'quantity': qty,
                'picked': True,
                'company_id': company.id,
            })
            picking.with_context(skip_quality_checks=True, skip_backorder=True).button_validate()
            created_pickings |= picking
        return created_pickings

