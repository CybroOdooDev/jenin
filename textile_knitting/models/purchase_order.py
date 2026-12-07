from odoo import _, api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
    )
    knitting_requisition_id = fields.Many2one(
        'knitting.material.requisition',
        string='Material Requisition',
        readonly=True,
        copy=False,
    )
    knitting_production_id = fields.Many2one(
        'mrp.production',
        string='Knitting Order',
        readonly=True,
        copy=False,
    )
    knitting_production_count = fields.Integer(
        string='Knitting Orders Count',
        compute='_compute_knitting_production_count',
    )

    def _get_linked_knitting_productions(self):
        self.ensure_one()
        if self.state == 'cancel':
            return self.env['mrp.production']
        productions = self.knitting_production_id.filtered(lambda p: p.state != 'cancel')
        if self.knitting_program_id:
            productions |= self.knitting_program_id.production_ids.filtered(lambda p: p.state != 'cancel')
        return productions

    @api.depends(
        'state',
        'knitting_production_id',
        'knitting_production_id.state',
        'knitting_program_id.production_ids.state',
    )
    def _compute_knitting_production_count(self):
        for order in self:
            order.knitting_production_count = len(order._get_linked_knitting_productions())

    def action_view_knitting_productions(self):
        self.ensure_one()
        productions = self._get_linked_knitting_productions()
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Manufacturing Orders'),
            'res_model': 'mrp.production',
            'domain': [('id', 'in', productions.ids)],
            'context': {'default_production_type': 'knitting'},
        }
        if len(productions) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': productions.id,
            })
        else:
            action['view_mode'] = 'list,form'
        return action
