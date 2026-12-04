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

    total_warp_qty = fields.Float(
        string='Total Warp Qty',
        compute='_compute_yarn_totals',
        store=True,
        help='Total required warp yarn quantity summed across warp lines.',
    )

    total_weft_qty = fields.Float(
        string='Total Weft Qty',
        compute='_compute_yarn_totals',
        store=True,
        help='Total required weft yarn quantity summed across weft lines.',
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

    weft_line_ids = fields.One2many(
        'textile.warp.planning.weft.line',
        'planning_id',
        string='Weft Yarn Details',
        copy=True,
        help='Weft yarn lines detailing the weft yarns and quantities for construction.',
    )

    weave_structure = fields.Selection([
        ('plain', 'Plain'),
        ('twill', 'Twill'),
        ('satin', 'Satin'),
    ], string='Weave Structure', tracking=True,
        help='Weave pattern structure of the planned fabric.')

    epi = fields.Float(
        string='EPI',
        help='Ends per inch in the warp direction.',
    )

    ppi = fields.Float(
        string='PPI',
        help='Picks per inch in the weft direction.',
    )

    reed = fields.Char(
        string='Reed',
        help='Reed count or denting specification.',
    )

    fabric_width = fields.Float(
        string='Width',
        help='Target fabric width.',
    )

    fabric_width_uom = fields.Selection([
        ('inch', 'Inches'),
        ('cm', 'cm'),
    ], string='Width Unit', default='inch',
        help='Unit of measure for target fabric width.')

    gsm = fields.Float(
        string='GSM',
        help='Target fabric weight in grams per square meter.',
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

    @api.onchange('fabric_id')
    def _onchange_fabric_id(self):
        self.fabric_type_id = self.fabric_id.fabric_type_id if self.fabric_id else False
        self._sync_operation_workcenters(raise_on_mismatch=False)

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

    @api.depends('line_ids.required_quantity', 'weft_line_ids.required_quantity')
    def _compute_yarn_totals(self):
        for record in self:
            record.total_warp_qty = sum(record.line_ids.mapped('required_quantity'))
            record.total_weft_qty = sum(record.weft_line_ids.mapped('required_quantity'))

    @api.onchange(
        'planned_length',
        'planned_length_uom_id',
        'ppi',
        'fabric_width',
        'fabric_width_uom',
    )
    def _onchange_yarn_calc_params(self):
        self.line_ids._compute_required_quantity()
        self.weft_line_ids._compute_required_quantity()
        self._compute_yarn_totals()

    def _get_planned_length_meters(self):
        self.ensure_one()
        if self.planned_length <= 0:
            return 0.0
        meter_uom = self.env.ref('uom.product_uom_meter', raise_if_not_found=False)
        if meter_uom and self.planned_length_uom_id and self.planned_length_uom_id != meter_uom:
            try:
                return self.planned_length_uom_id._compute_quantity(
                    self.planned_length, meter_uom, raise_if_failure=True
                )
            except UserError:
                return self.planned_length
        return self.planned_length

    def _get_fabric_width_inches(self):
        self.ensure_one()
        if self.fabric_width <= 0:
            return 0.0
        if self.fabric_width_uom == 'cm':
            return self.fabric_width / 2.54
        return self.fabric_width

    @api.model
    def _is_weight_uom(self, uom):
        if not uom:
            return False
        weight_uoms = self.env['uom.uom']
        for xml_id in (
            'uom.product_uom_kgm',
            'uom.product_uom_gram',
            'uom.product_uom_ton',
            'uom.product_uom_lb',
            'uom.product_uom_oz',
        ):
            rec = self.env.ref(xml_id, raise_if_not_found=False)
            if rec:
                weight_uoms |= rec
        unit_uom = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        current = uom
        visited = set()
        while current and current.id not in visited:
            if current in weight_uoms:
                return True
            if unit_uom and current == unit_uom:
                return False
            visited.add(current.id)
            current = getattr(current, 'relative_uom_id', False)
        return False

    @api.model
    def _compute_yarn_weight(
        self, total_length_m, yarn_count, count_unit, waste_percent=0.0, target_uom=False
    ):
        """Convert total yarn length in meters and yarn count into target UoM weight."""
        if total_length_m <= 0 or yarn_count <= 0:
            return 0.0
        unit = count_unit or 'ne'
        if unit == 'ne':
            weight_kg = total_length_m / (1693.36 * yarn_count)
        elif unit == 'tex':
            weight_kg = (total_length_m * yarn_count) / 1000000.0
        elif unit == 'denier':
            weight_kg = (total_length_m * yarn_count) / 9000000.0
        else:
            return 0.0

        weight_kg *= 1.0 + (waste_percent or 0.0) / 100.0
        if target_uom and self._is_weight_uom(target_uom):
            kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
            if kg_uom and target_uom != kg_uom:
                try:
                    converted = kg_uom._compute_quantity(
                        weight_kg, target_uom, raise_if_failure=True
                    )
                    return target_uom.round(converted)
                except UserError:
                    pass
            return target_uom.round(weight_kg)
        return round(weight_kg, 2)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.warp.planning'
                ) or 'New'
            if vals.get('fabric_id') and not vals.get('fabric_type_id'):
                fabric = self.env['product.product'].browse(vals['fabric_id'])
                if fabric.fabric_type_id:
                    vals['fabric_type_id'] = fabric.fabric_type_id.id

        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            if record.fabric_type_id and 'operation_line_ids' not in vals:
                record._sync_operation_workcenters(raise_on_mismatch=False)
        return records

    def write(self, vals):
        if vals.get('fabric_id') and 'fabric_type_id' not in vals:
            fabric = self.env['product.product'].browse(vals['fabric_id'])
            vals = dict(vals, fabric_type_id=fabric.fabric_type_id.id or False)
        elif 'fabric_id' in vals and not vals['fabric_id'] and 'fabric_type_id' not in vals:
            vals = dict(vals, fabric_type_id=False)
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

        if self._is_create_mo_on_receipt_enabled():
            # Check yarn availability before creating MO when receipt-gated flow is enabled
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

            move_vals = production._get_move_raw_values(
                line.yarn_id,
                line.required_quantity,
                line.yarn_id.uom_id,
            )
            component_moves.append(fields.Command.create(move_vals))

        production_vals = {}
        if component_moves:
            production_vals['move_raw_ids'] = [fields.Command.clear()] + component_moves
        if workorder_commands:
            production_vals['workorder_ids'] = [fields.Command.clear()] + workorder_commands
        if production_vals:
            production.write(production_vals)

        # Confirm Manufacturing Order and reserve available stock
        production.action_confirm()
        production.action_assign()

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

    @api.model
    def _is_create_mo_on_receipt_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_base.create_mo_on_receipt')], limit=1)
        )
        return str(param.value).lower() in ('true', '1') if param else False

    def _get_mrp_source_location(self, company):
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            '|',
            ('company_id', '=', company.id),
            ('company_id', '=', False),
        ], limit=1)
        if picking_type:
            return (
                picking_type.default_location_src_id
                or picking_type.warehouse_id.lot_stock_id
            )
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', company.id),
        ], limit=1)
        return warehouse.lot_stock_id if warehouse else False

    def _get_yarn_shortages(self):
        company = self.company_id or self.env.company
        src_location = self._get_mrp_source_location(company)
        required_by_yarn = {}

        for line in self.line_ids:
            product = line.yarn_id

            if not product or line.required_quantity <= 0:
                continue

            required_by_yarn[product] = (
                required_by_yarn.get(product, 0.0) + line.required_quantity
            )

        self.env['stock.move'].flush_model()
        self.env['stock.move.line'].flush_model()
        self.env['stock.quant'].flush_model()
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        shortages = []
        for product, required_qty in required_by_yarn.items():
            is_storable = (
                product.is_storable
                if 'is_storable' in product._fields
                else product.type == 'product'
            )
            if is_storable:
                prod_ctx = product.with_company(company)
                if src_location:
                    prod_ctx = prod_ctx.with_context(location=src_location.id)
                prod_ctx.invalidate_recordset([
                    'qty_available',
                    'virtual_available',
                    'free_qty',
                    'incoming_qty',
                    'outgoing_qty',
                ])
                available_qty = prod_ctx.free_qty
            else:
                received_lines = (
                    self.purchase_ids.filtered(lambda po: po.state != 'cancel')
                    .mapped('order_line')
                    .filtered(lambda l: l.product_id == product)
                )
                available_qty = 0.0
                for po_line in received_lines:
                    if po_line.qty_received <= 0:
                        continue
                    line_uom = (
                        (po_line[po_uom_field] if po_uom_field else False)
                        or product.uom_id
                    )
                    available_qty += line_uom._compute_quantity(
                        po_line.qty_received, product.uom_id
                    )

            shortage_qty = required_qty - available_qty
            if product.uom_id.compare(shortage_qty, 0.0) > 0:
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
            if product.uom_id.compare(remaining_qty, 0.0) > 0:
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
            po_qty = product.uom_id._compute_quantity(
                quantity, po_uom, rounding_method='UP'
            )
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
            if 'is_material_po' in self.env['purchase.order']._fields:
                po_vals['is_material_po'] = True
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
        domain=[('is_material', '=', True), ('material_type', '=', 'yarn')],
        context={'default_is_material': True, 'default_material_type': 'yarn'},
        help='Warp yarn material required for this line.',
    )

    ends = fields.Integer(
        string='Ends',
        required=True,
        help='Number of warp ends allocated to this yarn.',
    )

    yarn_count = fields.Float(
        string='Yarn Count',
        help='Numeric yarn count used to calculate required quantity.',
    )

    yarn_count_unit = fields.Selection([
        ('ne', 'Ne'),
        ('tex', 'Tex'),
        ('denier', 'Denier'),
    ], string='Count Unit', default='ne',
        help='Count system for the warp yarn (Ne, Tex, or Denier).')

    waste_percent = fields.Float(
        string='Waste %',
        default=0.0,
        help='Optional wastage percentage added to the calculated warp yarn quantity.',
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity',
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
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

    @api.depends(
        'ends',
        'yarn_count',
        'yarn_count_unit',
        'waste_percent',
        'yarn_id',
        'yarn_id.uom_id',
        'planning_id.planned_length',
        'planning_id.planned_length_uom_id',
    )
    def _compute_required_quantity(self):
        for line in self:
            if line.yarn_count > 0 and line.ends > 0 and line.planning_id:
                length_m = line.planning_id._get_planned_length_meters()
                if length_m > 0:
                    line.required_quantity = line.planning_id._compute_yarn_weight(
                        line.ends * length_m,
                        line.yarn_count,
                        line.yarn_count_unit,
                        line.waste_percent,
                        line.uom_id,
                    )
                    continue
            line.required_quantity = line.required_quantity or 0.0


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


class TextileWarpPlanningWeftLine(models.Model):
    _name = 'textile.warp.planning.weft.line'
    _description = 'Warp Planning Weft Line'

    planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        required=True,
        ondelete='cascade',
        help='Parent warp planning record for this weft yarn line.',
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Weft Yarn',
        required=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'yarn')],
        context={'default_is_material': True, 'default_material_type': 'yarn'},
        help='Weft yarn material for this line.',
    )

    yarn_count = fields.Float(
        string='Yarn Count',
        help='Numeric yarn count used to calculate required weft quantity.',
    )

    yarn_count_unit = fields.Selection([
        ('ne', 'Ne'),
        ('tex', 'Tex'),
        ('denier', 'Denier'),
    ], string='Count Unit', default='ne',
        help='Count system for the weft yarn (Ne, Tex, or Denier).')

    weft_share_percent = fields.Float(
        string='Share %',
        default=100.0,
        help='Percentage of weft picks using this yarn.',
    )

    waste_percent = fields.Float(
        string='Waste %',
        default=0.0,
        help='Optional wastage percentage added to the calculated weft yarn quantity.',
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity',
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
        help='Required quantity of weft yarn in the yarn unit of measure.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='yarn_id.uom_id',
        readonly=True,
        help='Unit of measure of the selected weft yarn.',
    )

    remarks = fields.Char(
        string='Remarks',
        help='Additional notes or remarks for this weft yarn line.',
    )

    @api.depends(
        'yarn_count',
        'yarn_count_unit',
        'weft_share_percent',
        'waste_percent',
        'yarn_id',
        'yarn_id.uom_id',
        'planning_id.planned_length',
        'planning_id.planned_length_uom_id',
        'planning_id.ppi',
        'planning_id.fabric_width',
        'planning_id.fabric_width_uom',
    )
    def _compute_required_quantity(self):
        for line in self:
            planning = line.planning_id
            if line.yarn_count > 0 and planning:
                length_m = planning._get_planned_length_meters()
                width_in = planning._get_fabric_width_inches()
                if length_m > 0 and width_in > 0 and planning.ppi > 0:
                    share = (line.weft_share_percent or 100.0) / 100.0
                    total_length_m = planning.ppi * width_in * length_m * share
                    line.required_quantity = planning._compute_yarn_weight(
                        total_length_m,
                        line.yarn_count,
                        line.yarn_count_unit,
                        line.waste_percent,
                        line.uom_id,
                    )
                    continue
            line.required_quantity = line.required_quantity or 0.0