from odoo import api, fields, models


class StockPicking(models.Model):
    """Link Stock Transfers to Textile Waste records."""

    _inherit = 'stock.picking'

    waste_ids = fields.One2many(
        comodel_name='textile.waste',
        inverse_name='picking_id',
        string='Waste Records',
    )
    waste_count = fields.Integer(
        string='Waste Records',
        compute='_compute_waste_stats',
    )
    waste_qty_total = fields.Float(
        string='Recorded Waste Qty',
        compute='_compute_waste_stats',
    )

    @api.depends('waste_ids', 'waste_ids.quantity', 'waste_ids.state')
    def _compute_waste_stats(self):
        for picking in self:
            active = picking.waste_ids.filtered(lambda w: w.state != 'cancelled')
            picking.waste_count = len(active)
            picking.waste_qty_total = sum(active.mapped('quantity'))

    def action_record_waste(self):
        self.ensure_one()
        product = self.move_ids[:1].product_id
        lot = self.move_line_ids[:1].lot_id
        stage = 'incoming' if self.picking_type_code == 'incoming' else 'general'
        src_loc = self.location_dest_id if self.state == 'done' else self.location_id
        return {
            'name': self.env._('Record Waste'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.waste',
            'view_mode': 'form',
            'context': {
                'default_company_id': self.company_id.id,
                'default_picking_id': self.id,
                'default_product_id': product.id if product else False,
                'default_source_product_id': product.id if product else False,
                'default_lot_id': lot.id if lot else False,
                'default_stage': stage,
                'default_source_location_id': src_loc.id if src_loc.usage == 'internal' else False,
                'default_source_ref': self.name,
            },
        }

    def action_view_waste(self):
        self.ensure_one()
        action = {
            'name': self.env._('Waste Records'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.waste',
            'view_mode': 'list,form',
            'domain': [('picking_id', '=', self.id)],
            'context': {'default_picking_id': self.id},
        }
        if len(self.waste_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.waste_ids.id
        return action
