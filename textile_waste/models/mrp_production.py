from odoo import api, fields, models


class MrpProduction(models.Model):
    """Link Manufacturing Orders to Textile Waste records."""

    _inherit = 'mrp.production'

    waste_ids = fields.One2many(
        comodel_name='textile.waste',
        inverse_name='production_id',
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
        for mo in self:
            active = mo.waste_ids.filtered(lambda w: w.state != 'cancelled')
            mo.waste_count = len(active)
            mo.waste_qty_total = sum(active.mapped('quantity'))

    def action_record_waste(self):
        self.ensure_one()
        workcenter = getattr(self, 'knitting_machine_id', False) or self.workorder_ids[:1].workcenter_id
        lot = self.lot_producing_ids[:1]
        prod_type = getattr(self, 'production_type', False)
        stage = prod_type if prod_type in ('spinning', 'weaving', 'knitting', 'dyeing') else 'general'
        return {
            'name': self.env._('Record Waste'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.waste',
            'view_mode': 'form',
            'context': {
                'default_company_id': self.company_id.id,
                'default_production_id': self.id,
                'default_product_id': self.product_id.id,
                'default_source_product_id': self.product_id.id,
                'default_lot_id': lot.id if lot else False,
                'default_workcenter_id': workcenter.id if workcenter else False,
                'default_stage': stage,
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
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id},
        }
        if len(self.waste_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.waste_ids.id
        return action
