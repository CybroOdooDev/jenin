from odoo import _, fields, models
from odoo.exceptions import UserError


class HrExpense(models.Model):
    _inherit = 'hr.expense'

    textile_manufacturing_cost_ids = fields.One2many(
        'textile.manufacturing.additional.cost', 'source_expense_id',
        groups='mrp.group_mrp_manager', copy=False,
    )

    def action_reset(self):
        if self.env['textile.manufacturing.additional.cost'].sudo().search_count([('source_expense_id', 'in', self.ids)]):
            raise UserError(_('Remove the manufacturing cost allocations before resetting this expense.'))
        return super().action_reset()
