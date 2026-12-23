# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        res = super().button_validate()
        self._create_knitting_orders_from_receipt()
        return res

    def _create_knitting_orders_from_receipt(self):
        """Create Knitting Orders for confirmed programmes once shortage PO receipts validate."""
        if not self.env['knitting.program']._is_create_mo_on_receipt_enabled():
            return

        programs = self.env['knitting.program']
        for picking in self:
            if picking.state != 'done' or picking.picking_type_code != 'incoming':
                continue
            purchase_orders = (
                picking.purchase_id
                | picking.move_ids.mapped('purchase_line_id.order_id')
            )
            for order in purchase_orders:
                program = order.knitting_program_id or order.knitting_requisition_id.program_id
                if (
                    program
                    and program.state == 'confirmed'
                    and not program.has_active_production
                ):
                    programs |= program

        for program in programs:
            # Refresh stock availability caches after receipt validation.
            yarn_products = program.yarn_line_ids.mapped('yarn_product_id')
            yarn_products.invalidate_recordset(['qty_available'])
            program.yarn_line_ids.invalidate_recordset(['available_qty', 'shortage_qty'])
            program.invalidate_recordset(['has_yarn_shortage', 'has_active_production'])

            if program.has_yarn_shortage:
                continue

            pending_pickings = program.purchase_order_ids.filtered(
                lambda po: po.state in ('purchase', 'done')
            ).mapped('picking_ids').filtered(
                lambda pk: pk.picking_type_code == 'incoming' and pk.state not in ('done', 'cancel')
            )
            if pending_pickings:
                continue

            program._create_knitting_order_record(via_receipt=True)
