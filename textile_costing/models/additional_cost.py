from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TextileManufacturingAdditionalCost(models.Model):
    _name = 'textile.manufacturing.additional.cost'
    _description = 'Manufacturing Additional Reporting Cost'
    _check_company_auto = True
    _order = 'id'

    production_id = fields.Many2one('mrp.production', required=True, ondelete='cascade', index=True, check_company=True)
    company_id = fields.Many2one(related='production_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    category = fields.Selection([
        ('utilities', 'Utilities'), ('overhead', 'Factory Overhead'),
        ('quality', 'Quality and Laboratory'), ('transport', 'Production Transport'),
        ('external', 'External Processing'), ('other', 'Other Production Cost'),
    ], required=True, default='other')
    description = fields.Char(required=True)
    amount = fields.Monetary(required=True, currency_field='currency_id')
    source_bill_line_id = fields.Many2one(
        'account.move.line', string='Source Vendor Bill Line', check_company=True,
        groups='account.group_account_invoice', ondelete='restrict',
        domain="[('company_id', '=', company_id), ('move_id.state', '=', 'posted'), ('move_id.move_type', '=', 'in_invoice')]",
        help='Optional source reference. Enter the portion assigned to this order in the company currency. The sum across orders cannot exceed the bill line amount.',
    )
    source_bill_id = fields.Many2one(related='source_bill_line_id.move_id', store=True, index=True,
                                     groups='account.group_account_invoice')
    _amount_nonnegative = models.Constraint('CHECK(amount >= 0)', 'Additional cost cannot be negative.')
    _source_unique_per_order = models.Constraint(
        'UNIQUE(production_id, source_bill_line_id)',
        'The same vendor bill line cannot be added twice to one manufacturing order.',
    )

    @api.constrains('source_bill_line_id')
    def _check_source_bill_line(self):
        for line in self:
            bill_line = line.source_bill_line_id
            if bill_line and (bill_line.move_id.state != 'posted' or bill_line.move_id.move_type != 'in_invoice'):
                raise ValidationError(_('The source must be a posted vendor bill line.'))

    @api.constrains('source_bill_line_id', 'amount', 'production_id')
    def _check_bill_line_allocation_limit(self):
        sources = self.mapped('source_bill_line_id').sorted('id')
        if not sources:
            return
        # A physical row update makes concurrent allocators retry under
        # PostgreSQL's repeatable-read isolation; a row lock alone can leave
        # the waiting transaction with an older allocation snapshot.
        self.env.cr.execute(
            'UPDATE account_move_line SET id = id WHERE id IN '
            '(SELECT id FROM account_move_line WHERE id IN %s ORDER BY id FOR NO KEY UPDATE)',
            [tuple(sources.ids)],
        )
        self.flush_model(['source_bill_line_id', 'amount'])
        self.env.cr.execute(
            'SELECT source_bill_line_id, SUM(amount) '
            'FROM textile_manufacturing_additional_cost '
            'WHERE source_bill_line_id IN %s GROUP BY source_bill_line_id',
            [tuple(sources.ids)],
        )
        allocated = dict(self.env.cr.fetchall())
        for source in sources:
            # A vendor bill's debit balance is the tax-exclusive amount in
            # company currency, including the rate fixed when it was posted.
            if source.company_id.currency_id.compare_amounts(
                    allocated.get(source.id, 0), max(source.balance, 0)) > 0:
                raise ValidationError(_(
                    'The total assigned to manufacturing orders exceeds the source vendor bill line amount.'
                ))
