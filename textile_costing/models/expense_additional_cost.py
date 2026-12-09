from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AdditionalCost(models.Model):
    _inherit = 'textile.manufacturing.additional.cost'

    source_expense_id = fields.Many2one(
        'hr.expense', string='Source Expense', check_company=True, ondelete='restrict',
        groups='hr_expense.group_hr_expense_user', index=True,
    )
    _expense_unique_per_order = models.Constraint(
        'UNIQUE(production_id, source_expense_id)',
        'The same expense cannot be added twice to one manufacturing order.',
    )

    @api.constrains('source_expense_id', 'source_bill_line_id', 'amount', 'production_id')
    def _check_expense_allocation(self):
        sources = self.sudo().mapped('source_expense_id').sorted('id')
        if not sources:
            return
        self.env.cr.execute(
            'UPDATE hr_expense SET id = id WHERE id IN '
            '(SELECT id FROM hr_expense WHERE id IN %s ORDER BY id FOR NO KEY UPDATE)',
            [tuple(sources.ids)],
        )
        self.flush_model(['source_expense_id', 'amount'])
        self.env.cr.execute(
            'SELECT source_expense_id, SUM(amount) FROM textile_manufacturing_additional_cost '
            'WHERE source_expense_id IN %s GROUP BY source_expense_id', [tuple(sources.ids)],
        )
        totals = dict(self.env.cr.fetchall())
        for line in self.sudo().filtered('source_expense_id'):
            expense = line.source_expense_id
            if line.source_bill_line_id or expense.existing_bill_id:
                raise ValidationError(_('Use a vendor bill line or a direct expense as the source, not both.'))
            if expense.state not in ('posted', 'in_payment', 'paid'):
                raise ValidationError(_('Only posted expenses can be assigned to manufacturing orders.'))
        for expense in sources:
            if expense.company_currency_id.compare_amounts(totals.get(expense.id, 0), max(expense.untaxed_amount, 0)) > 0:
                raise ValidationError(_('The total assigned exceeds the untaxed expense amount.'))
