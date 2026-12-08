from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    knitting_program_line_id = fields.Many2one(
        'knitting.program.line',
        string='Knitting Programme Line',
        copy=False,
    )

    def _adjust_procure_method(self, picking_type_code=False):
        super()._adjust_procure_method(picking_type_code=picking_type_code)
        for move in self:
            program = move.knitting_program_line_id.program_id
            if program and program.purchase_order_ids.filtered(
                lambda po: po.state != 'cancel'
                and move.product_id in po.order_line.mapped('product_id')
            ):
                move.procure_method = 'make_to_stock'
