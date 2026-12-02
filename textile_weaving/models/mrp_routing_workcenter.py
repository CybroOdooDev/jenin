from odoo import api, fields, models


class MrpRoutingWorkcenter(models.Model):
    _inherit = 'mrp.routing.workcenter'

    bom_id = fields.Many2one(required=False)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related=False,
        compute='_compute_company_id',
        precompute=True,
        store=True,
        readonly=False,
    )

    @api.depends('bom_id.company_id', 'workcenter_id.company_id')
    def _compute_company_id(self):
        for record in self:
            if record.bom_id:
                record.company_id = record.bom_id.company_id
            else:
                record.company_id = record.workcenter_id.company_id or self.env.company
