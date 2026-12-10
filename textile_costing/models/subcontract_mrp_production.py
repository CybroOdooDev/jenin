from odoo import fields, models
from odoo.tools import float_round


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    textile_subcontract_charge = fields.Monetary(
        compute='_compute_textile_subcontract_charge', currency_field='textile_cost_currency_id',
        string='Subcontract Charge (Included in Extra Cost)',
        help='For subcontract orders this is the extra production cost Odoo records from the subcontract receipt. It is already included in the total.',
    )
    textile_subcontract_current_charge = fields.Monetary(
        compute='_compute_textile_subcontract_source', currency_field='textile_cost_currency_id',
        string='Current Bill or Purchase Order Charge',
        help='Comparison based on Odoo purchase valuation for completed receipts. It does not change the recorded order cost or inventory value.',
    )
    textile_subcontract_source_difference = fields.Monetary(
        compute='_compute_textile_subcontract_source', currency_field='textile_cost_currency_id',
        string='Current Charge Less Recorded Charge',
    )
    textile_subcontract_source_available = fields.Boolean(compute='_compute_textile_subcontract_source')
    textile_subcontract_updated_total = fields.Monetary(
        compute='_compute_textile_subcontract_source', currency_field='textile_cost_currency_id',
        string='Reporting Cost with Current Subcontract Charge', groups='mrp.group_mrp_manager',
        help='Reporting total with the current bill or purchase-order difference included once. Excludes separately allocated payroll.')
    textile_subcontract_updated_main = fields.Monetary(
        compute='_compute_textile_subcontract_source', currency_field='textile_cost_currency_id',
        string='Main Product Reporting Cost with Current Charge', groups='mrp.group_mrp_manager')

    def _compute_textile_subcontract_source(self):
        for production in self:
            total = 0.0
            baseline = 0.0
            available = False
            complete = True
            may_read_sources = (self.env.user.has_group('purchase.group_purchase_user') and
                                self.env.user.has_group('account.group_account_invoice'))
            finished = production.move_finished_ids.filtered(
                lambda m: m.state == 'done' and m.product_id == production.product_id
            ) if may_read_sources else production.move_finished_ids.browse()
            for move in finished:
                receipts = move.move_dest_ids.filtered(
                    lambda m: m.state == 'done' and m.is_subcontract and
                    'purchase_line_id' in m._fields and m.purchase_line_id
                ).sorted('create_date', reverse=True)
                quantity = move._get_valued_qty()
                if not receipts or not quantity:
                    if quantity:
                        complete = False
                    continue
                receipt = receipts[:1].with_company(production.company_id)
                bill = receipt.with_context(valuation_without_extra=True)._get_value_from_account_move(quantity)
                posted_bills = receipt.purchase_line_id.invoice_lines.filtered(
                    lambda line: line.move_id.state == 'posted' and line.move_type in ('in_invoice', 'in_refund'))
                if posted_bills and bill['quantity'] <= 0:
                    complete = False
                    continue
                quotation = receipt._get_value_from_quotation(quantity - bill['quantity'])
                if production.product_id.uom_id.compare(bill['quantity'] + quotation['quantity'], quantity) < 0:
                    complete = False
                    continue
                total += bill['value'] + quotation['value']
                baseline += production.extra_cost * quantity
                available = True
            available = available and complete
            production.textile_subcontract_source_available = available
            production.textile_subcontract_current_charge = total if available else 0
            production.textile_subcontract_source_difference = total - baseline if available else 0
            updated_total = updated_main = 0
            if available and self.env.user.has_group('mrp.group_mrp_manager'):
                finished_moves = production.move_finished_ids.filtered(
                    lambda m: m.state == 'done' and not m.product_id.uom_id.is_zero(m._get_valued_qty()))
                main_moves = finished_moves.filtered(lambda m: m.product_id == production.product_id)
                share = float_round(1 - sum((finished_moves - main_moves).mapped('cost_share')) / 100,
                                    precision_rounding=0.0001)
                updated_total = production.textile_management_total_cost + total - baseline
                updated_main = production.textile_management_main_cost + (total - baseline) * share if main_moves else 0
            production.textile_subcontract_updated_total = updated_total
            production.textile_subcontract_updated_main = updated_main

    def _compute_textile_subcontract_charge(self):
        for production in self:
            production.textile_subcontract_charge = (
                production.textile_extra_cost if production.bom_id.type == 'subcontract' else 0
            )
