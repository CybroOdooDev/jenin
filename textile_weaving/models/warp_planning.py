from odoo import _, api, fields, models
from odoo.exceptions import UserError

WEAVING_OPERATION_XML_IDS = (
    'textile_weaving.operation_warping',
    'textile_weaving.operation_sizing',
    'textile_weaving.operation_weaving',
)


class TextileWarpPlanning(models.Model):
    _name = 'textile.warp.planning'
    _description = 'Warp Planning'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        help='Unique sequence reference for the warp planning record.',
    )

    planning_date = fields.Date(
        string='Planning Date',
        default=fields.Date.today,
        required=True,
        help='Date on which the warp planning is scheduled.',
    )

    fabric_id = fields.Many2one(
        'product.product',
        string='Fabric',
        required=True,
        tracking=True,
        domain=[('is_material', '=', True)],
        context={'default_is_material': True},
        help='Fabric material to be produced from this warp plan.',
    )

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        tracking=True,
        help='Fabric type used to assign matching work centers when confirming.',
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        help='Company associated with this warp planning record.',
    )

    total_ends = fields.Integer(
        string='Total Ends',
        compute='_compute_total_ends',
        store=True,
        help='Total number of warp ends summed across all warp yarn lines.',
    )

    planned_length = fields.Float(
        string='Planned Length',
        tracking=True,
        help='Planned warp length to be produced, used as the manufacturing order quantity.',
    )

    planned_length_uom_id = fields.Many2one(
        'uom.uom',
        string='Length UoM',
        default=lambda self: self.env.ref('uom.product_uom_meter', raise_if_not_found=False),
        help='Unit of measure for the planned warp length.',
    )

    line_ids = fields.One2many(
        'textile.warp.planning.line',
        'planning_id',
        string='Warp Yarn Details',
        help='Warp yarn lines detailing the yarns, ends, lengths, and quantities required.',
    )

    operation_line_ids = fields.One2many(
        'textile.warp.planning.operation',
        'planning_id',
        string='Operations',
        copy=True,
        default=lambda self: self._default_operation_line_ids(),
        help='Operations to be created on the manufacturing order in sequence order.',
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
        copy=False,
        tracking=True,
        help='Manufacturing order created when this warp plan is confirmed.',
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_material', 'Waiting for Materials'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled')
    ], default='draft', string='Status', tracking=True,
        help='Current status of the warp planning workflow.')

    production_count = fields.Integer(
        string="Manufacturing Order Count",
        compute="_compute_production_count",
        help="Number of manufacturing orders linked to this warp plan.",
    )

    purchase_ids = fields.One2many(
        'purchase.order',
        'warp_planning_id',
        string='Purchase Orders',
        readonly=True,
        help='Purchase orders generated for yarn shortages in this warp plan.',
    )

    purchase_count = fields.Integer(
        string="Purchase Orders",
        compute="_compute_purchase_count",
        help="Number of purchase orders linked to this warp plan.",
    )

    @api.model
    def _default_operation_line_ids(self):
        commands = []
        for xml_id in WEAVING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation:
                continue
            commands.append(fields.Command.create({
                'sequence': operation.sequence,
                'operation_id': operation.id,
                'name': operation.name,
                'workcenter_id': operation.workcenter_id.id if operation.workcenter_id else False,
                'duration_expected': operation.time_cycle or operation.time_cycle_manual,
            }))
        return commands

    @api.onchange('fabric_type_id')
    def _onchange_fabric_type_id(self):
        self._sync_operation_workcenters(raise_on_mismatch=False)

    def _sync_operation_workcenters(self, raise_on_mismatch=True):
        for record in self:
            for op_line in record.operation_line_ids:
                if op_line.operation_id:
                    workcenter = record._get_workcenter_for_operation(
                        op_line.operation_id, raise_on_mismatch=raise_on_mismatch
                    )
                    if workcenter:
                        op_line.workcenter_id = workcenter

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

        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            if vals.get('fabric_type_id') and 'operation_line_ids' not in vals:
                record._sync_operation_workcenters(raise_on_mismatch=False)
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'fabric_type_id' in vals and 'operation_line_ids' not in vals:
            self.filtered(lambda r: r.state == 'draft')._sync_operation_workcenters(
                raise_on_mismatch=False
            )
        return res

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
            raise UserError(_("Please select a fabric."))

        if self.planned_length <= 0:
            raise UserError(_("Planned length must be greater than zero."))

        if not self.line_ids:
            raise UserError(_("Please add at least one yarn line."))

        for line in self.line_ids:
            if line.ends <= 0:
                raise UserError(
                    _("Ends must be greater than zero for yarn '%s'.")
                    % line.yarn_id.display_name
                )
            if line.required_quantity <= 0:
                raise UserError(
                    _("Required quantity must be greater than zero for yarn '%s'.")
                    % line.yarn_id.display_name
                )

        # Check yarn availability
        shortages = self._get_yarn_shortages()

        if shortages:
            active_purchases = self.purchase_ids.filtered(
                lambda po: po.state != 'cancel'
            )
            uncovered_shortages = self._get_uncovered_shortages(
                shortages, active_purchases
            )

            if uncovered_shortages:
                purchase_orders = self._create_shortage_purchase_orders(
                    uncovered_shortages
                )
                active_purchases |= purchase_orders

            if self.state == 'draft':
                self.state = 'waiting_material'

            return self._action_open_purchase_orders(active_purchases)

        production = self._create_manufacturing_order()

        # Open Manufacturing Order
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': production.id,
            'target': 'current',
        }

    def _action_open_purchase_orders(self, purchase_orders):
        self.ensure_one()
        if len(purchase_orders) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Purchase Order',
                'res_model': 'purchase.order',
                'view_mode': 'form',
                'res_id': purchase_orders.id,
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Orders',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', purchase_orders.ids)],
            'target': 'current',
        }

    def _create_manufacturing_order(self):
        self.ensure_one()

        if self.production_id:
            return self.production_id

        if not self.fabric_id:
            raise UserError(_("Please select a fabric."))

        if self.planned_length <= 0:
            raise UserError(_("Planned length must be greater than zero."))

        workorder_commands = self._prepare_workorder_commands()

        production_create_vals = {
            'product_id': self.fabric_id.id,
            'product_qty': self.planned_length,
            'warp_planning_id': self.id,
            'origin': self.name,
            'company_id': (self.company_id or self.env.company).id,
        }
        if self.planning_date:
            production_create_vals['date_start'] = fields.Datetime.to_datetime(
                self.planning_date
            )
        if self.planned_length_uom_id:
            try:
                self.planned_length_uom_id._compute_quantity(
                    1.0, self.fabric_id.uom_id, raise_if_failure=True
                )
            except UserError:
                raise UserError(_(
                    "Length UoM '%(plan_uom)s' is incompatible with Fabric UoM '%(fabric_uom)s'.",
                    plan_uom=self.planned_length_uom_id.display_name,
                    fabric_uom=self.fabric_id.uom_id.display_name,
                ))
            production_create_vals['uom_id'] = self.planned_length_uom_id.id

        # Create Manufacturing Order
        production = self.env['mrp.production'].create(production_create_vals)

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

        production_vals = {}
        if component_moves:
            production_vals['move_raw_ids'] = component_moves
        if workorder_commands:
            production_vals['workorder_ids'] = workorder_commands
        if production_vals:
            production.write(production_vals)

        # Confirm Manufacturing Order
        production.action_confirm()

        # Link MO with Warp Planning
        self.write({
            'production_id': production.id,
            'state': 'confirmed',
        })

        return production

    def _prepare_workorder_commands(self):
        self.ensure_one()
        if not self.operation_line_ids:
            return self._prepare_default_workorder_commands()

        workorder_commands = []
        for op_line in self.operation_line_ids.sorted(key=lambda r: (r.sequence, r.id)):
            workcenter = op_line.workcenter_id
            if op_line.operation_id:
                default_wc = op_line.operation_id.workcenter_id
                if not workcenter or (
                    self.fabric_type_id
                    and default_wc
                    and workcenter == default_wc
                    and default_wc.fabric_type_id != self.fabric_type_id
                ):
                    workcenter = self._get_workcenter_for_operation(op_line.operation_id)
            if not workcenter:
                raise UserError(
                    _("No work center configured for operation '%s'.")
                    % op_line.name
                )
            vals = {
                'name': op_line.name,
                'workcenter_id': workcenter.id,
                'sequence': op_line.sequence,
                'duration_expected': op_line.duration_expected,
            }
            if op_line.operation_id:
                vals['operation_id'] = op_line.operation_id.id
            workorder_commands.append(fields.Command.create(vals))
        return workorder_commands

    def _prepare_default_workorder_commands(self):
        self.ensure_one()
        workorder_commands = []
        for xml_id in WEAVING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation:
                raise UserError(
                    _("Default operation '%s' was not found. Please upgrade the Textile Weaving module.")
                    % xml_id
                )
            workcenter = self._get_workcenter_for_operation(operation)
            workorder_commands.append(fields.Command.create({
                'name': operation.name,
                'workcenter_id': workcenter.id,
                'operation_id': operation.id,
                'sequence': operation.sequence,
                'duration_expected': operation.time_cycle,
            }))
        return workorder_commands

    def _get_workcenter_for_operation(self, operation, raise_on_mismatch=True):
        self.ensure_one()
        default_wc = operation.workcenter_id
        if not default_wc:
            if raise_on_mismatch:
                raise UserError(
                    _("No work center configured on operation '%s'.")
                    % operation.name
                )
            return self.env['mrp.workcenter']

        fabric_type = self.fabric_type_id
        if not fabric_type:
            return default_wc

        company = self.company_id or self.env.company
        if default_wc.fabric_type_id == fabric_type and (
            not default_wc.company_id or default_wc.company_id == company
        ):
            return default_wc

        alt_wcs = default_wc.alternative_workcenter_ids.filtered(
            lambda wc: wc.active
            and wc.fabric_type_id == fabric_type
            and (not wc.company_id or wc.company_id == company)
        )
        if alt_wcs:
            return alt_wcs[0]

        fabric_wcs = self.env['mrp.workcenter'].search([
            ('fabric_type_id', '=', fabric_type.id),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
        ])
        if fabric_wcs:
            op_keywords = self._get_operation_keywords(operation, default_wc)
            matched_wcs = fabric_wcs.filtered(
                lambda wc: self._workcenter_matches_keywords(wc, op_keywords)
            )
            if matched_wcs:
                return matched_wcs[0]

            weaving_op = self.env.ref(
                'textile_weaving.operation_weaving', raise_if_not_found=False
            )
            if weaving_op and operation == weaving_op:
                other_keywords = self._get_other_operation_keywords(operation)
                general_wcs = fabric_wcs.filtered(
                    lambda wc: not self._workcenter_matches_keywords(wc, other_keywords)
                )
                if general_wcs:
                    return general_wcs[0]

        if default_wc.fabric_type_id and default_wc.fabric_type_id != fabric_type:
            if raise_on_mismatch:
                raise UserError(
                    _("No work center is configured for operation '%s' and fabric type '%s'.")
                    % (operation.name, fabric_type.display_name)
                )
            return self.env['mrp.workcenter']

        return default_wc

    def _get_operation_keywords(self, operation, workcenter=None):
        keywords = set()
        for value in (
            operation.name,
            workcenter.name if workcenter else False,
            workcenter.code if workcenter else False,
        ):
            if value:
                keywords.add(value.strip().lower())

        op_xml_id_keywords = {
            'textile_weaving.operation_warping': ('warp',),
            'textile_weaving.operation_sizing': ('sizing', 'size'),
            'textile_weaving.operation_weaving': ('weav', 'loom'),
        }
        for xml_id, stems in op_xml_id_keywords.items():
            ref_op = self.env.ref(xml_id, raise_if_not_found=False)
            if ref_op and ref_op == operation:
                keywords.update(stems)
        return keywords

    def _get_other_operation_keywords(self, operation):
        keywords = set()
        for xml_id in WEAVING_OPERATION_XML_IDS:
            other_op = self.env.ref(xml_id, raise_if_not_found=False)
            if other_op and other_op != operation:
                keywords.update(
                    self._get_operation_keywords(other_op, other_op.workcenter_id)
                )
        return keywords

    @staticmethod
    def _workcenter_matches_keywords(workcenter, keywords):
        haystack = f"{workcenter.name or ''} {workcenter.code or ''}".lower()
        return any(kw and kw in haystack for kw in keywords)

    def action_done(self):
        for record in self:
            if record.production_id and record.production_id.state != 'done':
                raise UserError(_(
                    "Cannot mark warp plan '%(plan)s' as done until Manufacturing Order '%(mo)s' is completed.",
                    plan=record.name,
                    mo=record.production_id.name,
                ))
            record.state = 'done'

    def action_cancel(self):
        for record in self:
            if record.state == 'done':
                raise UserError(_("You cannot cancel a completed warp plan."))
            if record.production_id:
                if record.production_id.state == 'done':
                    raise UserError(_(
                        "Cannot cancel warp plan '%(plan)s' because Manufacturing Order '%(mo)s' is already done.",
                        plan=record.name,
                        mo=record.production_id.name,
                    ))
                if record.production_id.state != 'cancel':
                    record.production_id.with_context(
                        skip_warp_planning_cancel=True
                    ).action_cancel()
            active_pos = record.purchase_ids.filtered(
                lambda po: po.state not in ('cancel', 'done')
            )
            if active_pos:
                active_pos.button_cancel()
            record.state = 'cancelled'

    def action_reset_to_draft(self):
        for record in self:
            if record.production_id and record.production_id.state != 'cancel':
                raise UserError(_(
                    "Cannot reset warp plan '%(plan)s' to draft while Manufacturing Order '%(mo)s' is active.",
                    plan=record.name,
                    mo=record.production_id.name,
                ))
            vals = {'state': 'draft'}
            if record.production_id and record.production_id.state == 'cancel':
                vals['production_id'] = False
            record.write(vals)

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
        required_by_yarn = {}

        for line in self.line_ids:
            product = line.yarn_id

            if not product or line.required_quantity <= 0:
                continue

            required_by_yarn[product] = (
                required_by_yarn.get(product, 0.0) + line.required_quantity
            )

        shortages = []
        for product, required_qty in required_by_yarn.items():
            shortage_qty = required_qty - product.free_qty

            if shortage_qty > 0:
                shortages.append({
                    'product': product,
                    'quantity': shortage_qty,
                })

        return shortages

    def _get_uom_field_name(self, model_name):
        model_fields = self.env[model_name]._fields
        for field_name in ('uom_id', 'product_uom_id', 'product_uom'):
            if field_name in model_fields:
                return field_name
        return None

    def _get_uncovered_shortages(self, shortages, active_purchases):
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        ordered_by_yarn = {}
        for po_line in active_purchases.mapped('order_line'):
            product = po_line.product_id
            if not product or po_line.product_qty <= 0:
                continue
            line_uom = (po_line[po_uom_field] if po_uom_field else False) or product.uom_id
            qty_in_product_uom = line_uom._compute_quantity(
                po_line.product_qty, product.uom_id
            )
            ordered_by_yarn[product] = (
                ordered_by_yarn.get(product, 0.0) + qty_in_product_uom
            )

        uncovered = []
        for shortage in shortages:
            product = shortage['product']
            remaining_qty = shortage['quantity'] - ordered_by_yarn.get(product, 0.0)
            if remaining_qty > 0:
                uncovered.append({
                    'product': product,
                    'quantity': remaining_qty,
                })
        return uncovered

    def _create_shortage_purchase_orders(self, shortages):
        self.ensure_one()

        company = self.company_id or self.env.company
        seller_uom_field = self._get_uom_field_name('product.supplierinfo')
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        # Group yarn shortages by vendor
        vendor_orders = {}

        for shortage in shortages:
            product = shortage['product']
            quantity = shortage['quantity']

            seller = product.seller_ids.filtered(
                lambda s: not s.company_id or s.company_id == company
            )[:1]

            if not seller:
                raise UserError(
                    _("No vendor configured for yarn: %s") % product.display_name
                )

            vendor = seller.partner_id

            if vendor not in vendor_orders:
                vendor_orders[vendor] = []

            po_uom = (seller[seller_uom_field] if seller_uom_field else False) or product.uom_id
            po_qty = product.uom_id._compute_quantity(quantity, po_uom)
            vendor_orders[vendor].append({
                'product': product,
                'quantity': po_qty,
                'uom_id': po_uom.id,
                'price': seller.price,
            })

        purchase_orders = self.env['purchase.order']

        # Create one PO per vendor
        for vendor, lines in vendor_orders.items():

            order_lines = []

            for line in lines:
                product = line['product']

                line_vals = {
                    'product_id': product.id,
                    'name': product.display_name,
                    'product_qty': line['quantity'],
                    'price_unit': line['price'],
                }
                if po_uom_field:
                    line_vals[po_uom_field] = line['uom_id']
                order_lines.append(fields.Command.create(line_vals))

            po_vals = {
                'partner_id': vendor.id,
                'warp_planning_id': self.id,
                'company_id': company.id,
                'order_line': order_lines,
            }
            if self.planning_date:
                po_vals['date_planned'] = fields.Datetime.to_datetime(
                    self.planning_date
                )

            purchase_order = self.env['purchase.order'].create(po_vals)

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
        ondelete='cascade',
        help='Parent warp planning record for this line.',
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Warp Yarn',
        required=True,
        domain=[('is_material', '=', True)],
        context={'default_is_material': True},
        help='Warp yarn material required for this line.',
    )

    ends = fields.Integer(
        string='Ends',
        required=True,
        help='Number of warp ends allocated to this yarn.',
    )

    required_length = fields.Float(
        string='Required Length',
        help='Required warp length for this yarn line.',
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity',
        help='Required quantity of warp yarn in the yarn unit of measure.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='yarn_id.uom_id',
        readonly=True,
        help='Unit of measure of the selected warp yarn.',
    )

    remarks = fields.Char(
        string='Remarks',
        help='Additional notes or remarks for this warp yarn line.',
    )

    @api.onchange('yarn_id')
    def _onchange_yarn_id(self):
        if self.yarn_id and not self.required_length and self.planning_id.planned_length:
            self.required_length = self.planning_id.planned_length


class TextileWarpPlanningOperation(models.Model):
    _name = 'textile.warp.planning.operation'
    _description = 'Warp Planning Operation'
    _order = 'sequence, id'

    planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        required=True,
        ondelete='cascade',
        help='Parent warp planning record for this operation.',
    )

    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Execution order of the operation.',
    )

    operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        string='Operation',
        help='Optional template operation to copy name, duration, and work center from.',
    )

    name = fields.Char(
        string='Operation Name',
        required=True,
        help='Name of the operation created on the manufacturing order.',
    )

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        required=True,
        help='Work center assigned to execute this operation.',
    )

    duration_expected = fields.Float(
        string='Expected Duration',
        default=60.0,
        help='Expected operation duration in minutes.',
    )

    @api.onchange('operation_id')
    def _onchange_operation_id(self):
        if not self.operation_id:
            return
        self.name = self.operation_id.name
        if self.operation_id.time_cycle or self.operation_id.time_cycle_manual:
            self.duration_expected = (
                self.operation_id.time_cycle or self.operation_id.time_cycle_manual
            )
        if self.planning_id:
            workcenter = self.planning_id._get_workcenter_for_operation(
                self.operation_id, raise_on_mismatch=False
            )
            if workcenter:
                self.workcenter_id = workcenter
                return
        if self.operation_id.workcenter_id:
            self.workcenter_id = self.operation_id.workcenter_id