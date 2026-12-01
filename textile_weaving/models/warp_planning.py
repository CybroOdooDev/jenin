from odoo import models, fields, api
from odoo.exceptions import UserError


class TextileWarpPlanning(models.Model):
    _name = 'textile.warp.planning'
    _description = 'Warp Planning'
    _rec_name = 'name'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    planning_date = fields.Date(
        string='Planning Date',
        default=fields.Date.today,
        required=True
    )

    fabric_id = fields.Many2one(
        'product.product',
        string='Fabric',
        required=True
    )

    total_ends = fields.Integer(
        string='Total Ends',
        compute='_compute_total_ends',
        store=True
    )

    planned_length = fields.Float(
        string='Planned Length'
    )

    line_ids = fields.One2many(
        'textile.warp.planning.line',
        'planning_id',
        string='Warp Yarn Details'
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
        copy=False
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled')
    ], default='draft', string='Status')

    production_count = fields.Integer(
        string="Manufacturing Order Count",
        compute="_compute_production_count"
    )

    purchase_ids = fields.One2many(
        'purchase.order',
        'warp_planning_id',
        string='Purchase Orders',
        readonly=True
    )

    purchase_count = fields.Integer(
        string="Purchase Orders",
        compute="_compute_purchase_count"
    )

    @api.depends('line_ids.ends')
    def _compute_total_ends(self):
        for record in self:
            record.total_ends = sum(record.line_ids.mapped('ends'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.warp.planning'
                ) or 'New'

        return super().create(vals_list)

    def action_confirm(self):
        self.ensure_one()

        # If MO already exists, open it instead of creating another one
        if self.production_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Manufacturing Order',
                'res_model': 'mrp.production',
                'view_mode': 'form',
                'res_id': self.production_id.id,
                'target': 'current',
            }

        if not self.fabric_id:
            raise UserError("Please select a fabric.")

        if not self.line_ids:
            raise UserError("Please add at least one yarn line.")
        # Check yarn availability
        shortages = self._get_yarn_shortages()

        if shortages:

            # Prevent duplicate Purchase Orders
            if self.purchase_ids:
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Purchase Orders',
                    'res_model': 'purchase.order',
                    'view_mode': 'list,form',
                    'domain': [('id', 'in', self.purchase_ids.ids)],
                    'target': 'current',
                }

            # Create Purchase Orders for shortages
            purchase_orders = self._create_shortage_purchase_orders(shortages)

            return {
                'type': 'ir.actions.act_window',
                'name': 'Purchase Orders',
                'res_model': 'purchase.order',
                'view_mode': 'list,form',
                'domain': [('id', 'in', purchase_orders.ids)],
                'target': 'current',
            }
        # Create Manufacturing Order
        production = self.env['mrp.production'].create({
            'product_id': self.fabric_id.id,
            'product_qty': self.planned_length,
            'warp_planning_id': self.id,
            'origin': self.name,
        })

        # Create yarn component moves
        component_moves = []

        for line in self.line_ids:
            if not line.yarn_id:
                continue

            if line.required_quantity <= 0:
                continue

            component_moves.append(fields.Command.create({
                'product_id': line.yarn_id.id,
                'uom_id': line.yarn_id.uom_id.id,
                'product_uom_qty': line.required_quantity,
                'location_id': production.location_src_id.id,
                'location_dest_id': production.location_dest_id.id,
            }))

        if component_moves:
            production.write({
                'move_raw_ids': component_moves,
            })

        # Confirm Manufacturing Order
        production.action_confirm()

        # Link MO with Warp Planning
        self.write({
            'production_id': production.id,
            'state': 'confirmed',
        })

        # Open Manufacturing Order
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': production.id,
            'target': 'current',
        }

    def action_done(self):
        for record in self:
            record.state = 'done'

    def action_cancel(self):
        for record in self:
            record.state = 'cancelled'

    def action_reset_to_draft(self):
        for record in self:
            record.state = 'draft'

    def _compute_production_count(self):
        for record in self:
            record.production_count = 1 if record.production_id else 0

    def action_view_production(self):
        self.ensure_one()

        if not self.production_id:
            return

        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': self.production_id.id,
            'target': 'current',
        }

    def _get_yarn_shortages(self):
        shortages = []

        for line in self.line_ids:
            product = line.yarn_id

            if not product:
                continue

            available_qty = product.free_qty
            required_qty = line.required_quantity

            shortage_qty = required_qty - available_qty

            if shortage_qty > 0:
                shortages.append({
                    'product': product,
                    'quantity': shortage_qty,
                })

        return shortages

    def _create_shortage_purchase_orders(self, shortages):
        self.ensure_one()

        # Group yarn shortages by vendor
        vendor_orders = {}

        for shortage in shortages:
            product = shortage['product']
            quantity = shortage['quantity']

            seller = product.seller_ids[:1]

            if not seller:
                raise UserError(
                    f"No vendor configured for yarn: {product.display_name}"
                )

            vendor = seller.partner_id

            if vendor not in vendor_orders:
                vendor_orders[vendor] = []

            vendor_orders[vendor].append({
                'product': product,
                'quantity': quantity,
                'price': seller.price,
            })

        purchase_orders = self.env['purchase.order']

        # Create one PO per vendor
        for vendor, lines in vendor_orders.items():

            order_lines = []

            for line in lines:
                product = line['product']

                order_lines.append(fields.Command.create({
                    'product_id': product.id,
                    'name': product.display_name,
                    'product_qty': line['quantity'],
                    'price_unit': line['price'],
                }))

            purchase_order = self.env['purchase.order'].create({
                'partner_id': vendor.id,
                'warp_planning_id': self.id,
                'order_line': order_lines,
            })

            purchase_orders |= purchase_order

        return purchase_orders

    def _compute_purchase_count(self):
        for record in self:
            record.purchase_count = len(record.purchase_ids)

    def action_view_purchase_orders(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Orders',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('warp_planning_id', '=', self.id)],
            'target': 'current',
        }


class TextileWarpPlanningLine(models.Model):
    _name = 'textile.warp.planning.line'
    _description = 'Warp Planning Line'

    planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        required=True,
        ondelete='cascade'
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Warp Yarn',
        required=True
    )

    ends = fields.Integer(
        string='Ends',
        required=True
    )

    required_length = fields.Float(
        string='Required Length'
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity (Kg)'
    )

    remarks = fields.Char(string='Remarks')