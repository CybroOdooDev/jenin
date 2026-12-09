from odoo import _, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    textile_manufacturing_cost_ids = fields.One2many(
        'textile.manufacturing.additional.cost', 'source_bill_id',
        string='Manufacturing Cost Allocations', groups='mrp.group_mrp_manager', copy=False,
    )

    def button_draft(self):
        if self.env['textile.manufacturing.additional.cost'].sudo().search_count([('source_bill_id', 'in', self.ids)]):
            raise UserError(_('Remove manufacturing cost allocations before resetting the bill.'))
        return super().button_draft()
