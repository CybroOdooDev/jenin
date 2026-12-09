from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SPINNING_OPERATION_XML_IDS = (
    'textile_spinning.operation_blow_room',
    'textile_spinning.operation_carding',
    'textile_spinning.operation_draw_frame',
    'textile_spinning.operation_roving',
    'textile_spinning.operation_ring_spinning',
    'textile_spinning.operation_winding',
)


class TextileSpinningPlan(models.Model):
    _name = 'textile.spinning.plan'
    _description = 'Spinning Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )

    planning_date = fields.Date(
        string='Planning Date',
        default=fields.Date.today,
        required=True,
        tracking=True,
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Target Yarn',
        required=True,
        tracking=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'yarn')],
        context={'default_is_material': True, 'default_material_type': 'yarn'},
        help='Finished yarn product to be spun.',
    )

    yarn_count = fields.Float(
        string='Target Yarn Count',
        help='Target linear density / count of the spun yarn.',
    )

    yarn_count_unit = fields.Selection([
        ('ne', 'Ne'),
        ('tex', 'Tex'),
        ('denier', 'Denier'),
    ], string='Count Unit', default='ne')

    tpi = fields.Float(
        string='Twist (TPI)',
        help='Turns per inch for ring spinning.',
    )

    planned_qty = fields.Float(
        string='Planned Yarn Qty',
        required=True,
        default=100.0,
        tracking=True,
        help='Planned output quantity of yarn.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        default=lambda self: self.env.ref('uom.product_uom_kgm', raise_if_not_found=False),
        help='Unit of measure for Planned Yarn Qty (defaults to kg).',
    )

    realization_percent = fields.Float(
        string='Realization %',
        default=85.0,
        help='Expected yarn yield percentage from raw fiber input (e.g. 85% = 15% process waste).',
    )

    total_blend_percent = fields.Float(
        string='Total Blend %',
        compute='_compute_mixing_totals',
        store=True,
    )

    total_fiber_qty = fields.Float(
        string='Total Fiber Required',
        compute='_compute_mixing_totals',
        store=True,
    )

    mixing_line_ids = fields.One2many(
        'textile.spinning.mixing.line',
        'plan_id',
        string='Fiber Mixing',
        copy=True,
    )

    operation_line_ids = fields.One2many(
        'textile.spinning.plan.operation',
        'plan_id',
        string='Spinning Operations',
        copy=True,
        default=lambda self: self._default_operation_line_ids(),
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
        copy=False,
        tracking=True,
    )

    production_count = fields.Integer(
        string='Manufacturing Orders',
        compute='_compute_counts',
    )

    purchase_ids = fields.One2many(
        'purchase.order',
        'spinning_plan_id',
        string='Purchase Orders',
        readonly=True,
    )

    purchase_count = fields.Integer(
        string='Purchase Orders',
        compute='_compute_counts',
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_material', 'Waiting for Fibers'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    notes = fields.Text(string='Notes')

    @api.model
    def _default_operation_line_ids(self):
        commands = []
        stage_map = {
            'textile_spinning.operation_blow_room': 'blow_room',
            'textile_spinning.operation_carding': 'carding',
            'textile_spinning.operation_draw_frame': 'draw_frame',
            'textile_spinning.operation_roving': 'roving',
            'textile_spinning.operation_ring_spinning': 'ring_spinning',
            'textile_spinning.operation_winding': 'winding',
        }
        for xml_id in SPINNING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation:
                continue
            commands.append(fields.Command.create({
                'sequence': operation.sequence,
                'stage': stage_map.get(xml_id, 'other'),
                'operation_id': operation.id,
                'name': operation.name,
                'workcenter_id': operation.workcenter_id.id if operation.workcenter_id else False,
                'duration_expected': operation.time_cycle or operation.time_cycle_manual,
            }))
        return commands

    @api.depends('mixing_line_ids.blend_percent', 'mixing_line_ids.required_quantity')
    def _compute_mixing_totals(self):
        for rec in self:
            rec.total_blend_percent = sum(rec.mixing_line_ids.mapped('blend_percent'))
            rec.total_fiber_qty = sum(rec.mixing_line_ids.mapped('required_quantity'))

    def _compute_counts(self):
        for rec in self:
            rec.production_count = 1 if rec.production_id else 0
            rec.purchase_count = len(rec.purchase_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.spinning.plan'
                ) or 'New'
        return super().create(vals_list)

    @api.model
    def _is_create_mo_on_receipt_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_base.create_mo_on_receipt')], limit=1)
        )
        return str(param.value).lower() in ('true', '1') if param else False

    @staticmethod
    def _get_uom_field_name(env, model_name):
        model_fields = env[model_name]._fields
        for field_name in ('uom_id', 'product_uom_id', 'product_uom'):
            if field_name in model_fields:
                return field_name
        return None

    def _get_mrp_source_location(self, company):
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            '|',
            ('company_id', '=', company.id),
            ('company_id', '=', False),
        ], order='sequence, id', limit=1)
        if picking_type:
            return (
                picking_type.default_location_src_id
                or picking_type.warehouse_id.lot_stock_id
            )
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', company.id),
        ], order='sequence, id', limit=1)
        return warehouse.lot_stock_id if warehouse else False

    def _get_required_fiber_quantities(self):
        self.ensure_one()
        required = {}
        for line in self.mixing_line_ids:
            if not line.fiber_id or line.required_quantity <= 0:
                continue
            required[line.fiber_id] = required.get(line.fiber_id, 0.0) + line.required_quantity
        return required

    def _get_fiber_shortages(self, extra_locations=None):
        company = self.company_id or self.env.company
        src_location = self._get_mrp_source_location(company)
        check_locations = self.env['stock.location']
        if src_location:
            check_locations |= src_location
        if extra_locations:
            check_locations |= extra_locations
        required_by_fiber = self._get_required_fiber_quantities()

        self.env['stock.move'].flush_model()
        self.env['stock.move.line'].flush_model()
        self.env['stock.quant'].flush_model()
        po_uom_field = self._get_uom_field_name(self.env, 'purchase.order.line')
        shortages = []

        for product, required_qty in required_by_fiber.items():
            is_storable = (
                product.is_storable
                if 'is_storable' in product._fields
                else product.type == 'product'
            )
            if is_storable:
                available_qty = 0.0
                locations_to_check = check_locations or [False]
                for loc in locations_to_check:
                    prod_ctx = product.with_company(company)
                    if loc:
                        prod_ctx = prod_ctx.with_context(location=loc.id)
                    prod_ctx.invalidate_recordset([
                        'qty_available', 'virtual_available', 'free_qty',
                        'incoming_qty', 'outgoing_qty',
                    ])
                    available_qty += prod_ctx.free_qty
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
                    line_uom = (po_line[po_uom_field] if po_uom_field else False) or product.uom_id
                    available_qty += line_uom._compute_quantity(po_line.qty_received, product.uom_id)

            shortage_qty = required_qty - available_qty
            if product.uom_id.compare(shortage_qty, 0.0) > 0:
                shortages.append({'product': product, 'quantity': shortage_qty})

        return shortages

    def _get_uncovered_shortages(self, shortages, active_purchases):
        po_uom_field = self._get_uom_field_name(self.env, 'purchase.order.line')
        ordered_by_fiber = {}
        for po in active_purchases:
            for po_line in po.order_line:
                if not po_line.product_id or po_line.product_qty <= 0:
                    continue
                line_uom = (po_line[po_uom_field] if po_uom_field else False) or po_line.product_id.uom_id
                qty = line_uom._compute_quantity(po_line.product_qty, po_line.product_id.uom_id)
                ordered_by_fiber[po_line.product_id] = (
                    ordered_by_fiber.get(po_line.product_id, 0.0) + qty
                )
        uncovered = []
        for shortage in shortages:
            product = shortage['product']
            remaining = shortage['quantity'] - ordered_by_fiber.get(product, 0.0)
            if product.uom_id.compare(remaining, 0.0) > 0:
                uncovered.append({'product': product, 'quantity': remaining})
        return uncovered

    def _create_shortage_purchase_orders(self, shortages):
        self.ensure_one()
        company = self.company_id or self.env.company
        seller_uom_field = self._get_uom_field_name(self.env, 'product.supplierinfo')
        po_uom_field = self._get_uom_field_name(self.env, 'purchase.order.line')
        vendor_orders = {}

        for shortage in shortages:
            product = shortage['product']
            quantity = shortage['quantity']
            seller = product.seller_ids.filtered(
                lambda s: not s.company_id or s.company_id == company
            )[:1]
            if not seller:
                raise UserError(_("No vendor configured for fiber: %s") % product.display_name)
            po_uom = (seller[seller_uom_field] if seller_uom_field else False) or product.uom_id
            po_qty = product.uom_id._compute_quantity(quantity, po_uom, rounding_method='UP')
            vendor_orders.setdefault(seller.partner_id, []).append({
                'product': product,
                'quantity': po_qty,
                'uom_id': po_uom.id,
                'price': seller.price,
            })

        purchase_orders = self.env['purchase.order']
        for vendor, lines in vendor_orders.items():
            order_lines = []
            for item in lines:
                line_vals = {
                    'product_id': item['product'].id,
                    'name': item['product'].display_name,
                    'product_qty': item['quantity'],
                    'price_unit': item['price'],
                }
                if po_uom_field:
                    line_vals[po_uom_field] = item['uom_id']
                order_lines.append(fields.Command.create(line_vals))

            po_vals = {
                'partner_id': vendor.id,
                'spinning_plan_id': self.id,
                'company_id': company.id,
                'origin': self.name,
                'order_line': order_lines,
            }
            if 'is_material_po' in self.env['purchase.order']._fields:
                po_vals['is_material_po'] = True
            if self.planning_date:
                po_vals['date_planned'] = fields.Datetime.to_datetime(self.planning_date)
            purchase_orders |= self.env['purchase.order'].create(po_vals)
        return purchase_orders

    def action_schedule_stages(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Stages can only be scheduled while in Draft."))
            ops = rec.operation_line_ids.sorted(key=lambda r: (r.sequence, r.id))
            if not ops:
                continue
            current_start = ops[0].date_start or (
                fields.Datetime.to_datetime(rec.planning_date)
                if rec.planning_date
                else fields.Datetime.now()
            )
            for op in ops:
                start = op.date_start if op == ops[0] and op.date_start else current_start
                duration_mins = op.duration_expected if op.duration_expected > 0 else 60.0
                end = start + timedelta(minutes=duration_mins)
                op.write({'date_start': start, 'date_finished': end})
                current_start = end

    def action_confirm(self):
        self.ensure_one()
        if self.production_id:
            return self.action_view_production()
        if not self.yarn_id:
            raise UserError(_("Please select a target yarn."))
        if self.planned_qty <= 0:
            raise UserError(_("Planned Yarn Qty must be greater than zero."))
        if not self.mixing_line_ids:
            raise UserError(_("Please add at least one raw fiber mixing line."))
        for line in self.mixing_line_ids:
            if line.required_quantity <= 0:
                raise UserError(_(
                    "Required quantity must be greater than zero for fiber '%s'.",
                    line.fiber_id.display_name,
                ))

        if self._is_create_mo_on_receipt_enabled():
            shortages = self._get_fiber_shortages()
            if shortages:
                active_purchases = self.purchase_ids.filtered(lambda po: po.state != 'cancel')
                uncovered = self._get_uncovered_shortages(shortages, active_purchases)
                if uncovered:
                    active_purchases |= self._create_shortage_purchase_orders(uncovered)
                if self.state == 'draft':
                    self.state = 'waiting_material'
                return self._action_open_purchase_orders(active_purchases)

        self._create_manufacturing_order()
        return self.action_view_production()

    def _create_manufacturing_order(self):
        self.ensure_one()
        if self.production_id:
            return self.production_id

        wo_fields = self.env['mrp.workorder']._fields
        workorder_commands = []
        for op_line in self.operation_line_ids.sorted(key=lambda r: (r.sequence, r.id)):
            if not op_line.workcenter_id:
                raise UserError(_("No work center configured for operation '%s'.", op_line.name))
            vals = {
                'name': op_line.name,
                'workcenter_id': op_line.workcenter_id.id,
                'sequence': op_line.sequence,
                'duration_expected': op_line.duration_expected,
            }
            if op_line.operation_id:
                vals['operation_id'] = op_line.operation_id.id
            if op_line.date_start and 'date_start' in wo_fields:
                vals['date_start'] = op_line.date_start
            if op_line.date_finished and 'date_finished' in wo_fields:
                vals['date_finished'] = op_line.date_finished
            workorder_commands.append(fields.Command.create(vals))

        mo_vals = {
            'product_id': self.yarn_id.id,
            'product_qty': self.planned_qty,
            'spinning_plan_id': self.id,
            'origin': self.name,
            'company_id': (self.company_id or self.env.company).id,
        }
        scheduled_starts = [op.date_start for op in self.operation_line_ids if op.date_start]
        if scheduled_starts:
            mo_vals['date_start'] = min(scheduled_starts)
        elif self.planning_date:
            mo_vals['date_start'] = fields.Datetime.to_datetime(self.planning_date)
        if self.uom_id:
            unit_uom = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
            if unit_uom and self.yarn_id.uom_id == unit_uom and self.uom_id != unit_uom:
                raise UserError(_(
                    "Target Yarn '%(yarn)s' has Unit of Measure '%(yarn_uom)s', which is incompatible with '%(plan_uom)s'. "
                    "Please set the Yarn product's Unit of Measure to kg (or a weight unit).",
                    yarn=self.yarn_id.display_name,
                    yarn_uom=self.yarn_id.uom_id.display_name,
                    plan_uom=self.uom_id.display_name,
                ))
            try:
                self.uom_id._compute_quantity(1.0, self.yarn_id.uom_id, raise_if_failure=True)
            except UserError:
                raise UserError(_(
                    "UoM '%(plan_uom)s' is incompatible with Target Yarn UoM '%(yarn_uom)s'.",
                    plan_uom=self.uom_id.display_name,
                    yarn_uom=self.yarn_id.uom_id.display_name,
                ))
            mo_vals['uom_id'] = self.uom_id.id

        production = self.env['mrp.production'].create(mo_vals)

        component_moves = []
        for product, required_qty in self._get_required_fiber_quantities().items():
            move_vals = production._get_move_raw_values(product, required_qty, product.uom_id)
            component_moves.append(fields.Command.create(move_vals))

        write_vals = {}
        if component_moves:
            write_vals['move_raw_ids'] = [fields.Command.clear()] + component_moves
        if workorder_commands:
            write_vals['workorder_ids'] = [fields.Command.clear()] + workorder_commands
        if write_vals:
            production.write(write_vals)

        production.action_confirm()
        production.action_assign()
        production.button_plan()

        self.write({'production_id': production.id, 'state': 'confirmed'})
        return production

    def action_done(self):
        for rec in self:
            if rec.production_id and rec.production_id.state != 'done':
                raise UserError(_(
                    "Cannot mark spinning plan '%(plan)s' as done until MO '%(mo)s' is completed.",
                    plan=rec.name,
                    mo=rec.production_id.name,
                ))
            rec.state = 'done'

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(_("You cannot cancel a completed spinning plan."))
            if rec.production_id:
                if rec.production_id.state == 'done':
                    raise UserError(_(
                        "Cannot cancel spinning plan '%(plan)s' because MO '%(mo)s' is already done.",
                        plan=rec.name,
                        mo=rec.production_id.name,
                    ))
                if rec.production_id.state != 'cancel':
                    rec.production_id.with_context(skip_spinning_plan_cancel=True).action_cancel()
            active_pos = rec.purchase_ids.filtered(lambda po: po.state not in ('cancel', 'done'))
            if active_pos:
                active_pos.button_cancel()
            rec.state = 'cancelled'

    def action_reset_to_draft(self):
        for rec in self:
            if rec.production_id and rec.production_id.state != 'cancel':
                raise UserError(_(
                    "Cannot reset spinning plan '%(plan)s' to draft while MO '%(mo)s' is active.",
                    plan=rec.name,
                    mo=rec.production_id.name,
                ))
            vals = {'state': 'draft'}
            if rec.production_id and rec.production_id.state == 'cancel':
                vals['production_id'] = False
            rec.write(vals)

    def action_view_production(self):
        self.ensure_one()
        if not self.production_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': _('Manufacturing Order'),
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': self.production_id.id,
            'target': 'current',
        }

    def action_view_purchase_orders(self):
        self.ensure_one()
        return self._action_open_purchase_orders(self.purchase_ids)

    def _action_open_purchase_orders(self, purchase_orders):
        self.ensure_one()
        if len(purchase_orders) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Purchase Order'),
                'res_model': 'purchase.order',
                'view_mode': 'form',
                'res_id': purchase_orders.id,
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Orders'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', purchase_orders.ids)],
            'target': 'current',
        }


class TextileSpinningMixingLine(models.Model):
    _name = 'textile.spinning.mixing.line'
    _description = 'Spinning Fiber Mixing Line'

    plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Plan',
        required=True,
        ondelete='cascade',
    )

    fiber_id = fields.Many2one(
        'product.product',
        string='Raw Fiber',
        required=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'raw_fiber')],
        context={'default_is_material': True, 'default_material_type': 'raw_fiber'},
    )

    blend_percent = fields.Float(
        string='Blend %',
        default=100.0,
        help='Percentage of this fiber in the total mix.',
    )

    waste_percent = fields.Float(
        string='Extra Waste %',
        default=0.0,
    )

    required_quantity = fields.Float(
        string='Required Fiber Qty',
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='fiber_id.uom_id',
        readonly=True,
    )

    remarks = fields.Char(string='Remarks')

    @api.depends(
        'plan_id.planned_qty',
        'plan_id.uom_id',
        'plan_id.realization_percent',
        'blend_percent',
        'waste_percent',
        'fiber_id',
        'fiber_id.uom_id',
    )
    def _compute_required_quantity(self):
        unit_uom = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        for line in self:
            plan = line.plan_id
            if plan and plan.planned_qty > 0 and line.blend_percent > 0:
                realization = (plan.realization_percent or 100.0) / 100.0
                gross_input = plan.planned_qty / realization if realization > 0 else plan.planned_qty
                qty = gross_input * (line.blend_percent / 100.0) * (1.0 + (line.waste_percent or 0.0) / 100.0)
                if plan.uom_id and line.uom_id and plan.uom_id != line.uom_id:
                    if not (unit_uom and (plan.uom_id == unit_uom or line.uom_id == unit_uom)):
                        try:
                            qty = plan.uom_id._compute_quantity(qty, line.uom_id, raise_if_failure=True)
                        except UserError:
                            pass
                line.required_quantity = line.uom_id.round(qty) if line.uom_id else round(qty, 2)
            else:
                line.required_quantity = line.required_quantity or 0.0


class TextileSpinningPlanOperation(models.Model):
    _name = 'textile.spinning.plan.operation'
    _description = 'Spinning Plan Operation'
    _order = 'sequence, id'

    plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Plan',
        required=True,
        ondelete='cascade',
    )

    sequence = fields.Integer(string='Sequence', default=10)

    stage = fields.Selection([
        ('blow_room', 'Blow Room'),
        ('carding', 'Carding'),
        ('draw_frame', 'Draw Frame'),
        ('combing', 'Combing'),
        ('roving', 'Simplex / Roving'),
        ('ring_spinning', 'Ring Frame'),
        ('winding', 'Winding / Autoconer'),
        ('other', 'Other'),
    ], string='Stage', default='other')

    operation_id = fields.Many2one('mrp.routing.workcenter', string='Operation')
    name = fields.Char(string='Operation Name', required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', string='Work Center', required=True)
    duration_expected = fields.Float(string='Expected Duration (min)', default=60.0)
    date_start = fields.Datetime(string='Planned Start')
    date_finished = fields.Datetime(string='Planned End')

    @api.onchange('date_start', 'duration_expected')
    def _onchange_schedule_dates(self):
        if self.date_start and self.duration_expected > 0:
            self.date_finished = self.date_start + timedelta(minutes=self.duration_expected)

    @api.onchange('operation_id')
    def _onchange_operation_id(self):
        if not self.operation_id:
            return
        self.name = self.operation_id.name
        if self.operation_id.time_cycle or self.operation_id.time_cycle_manual:
            self.duration_expected = (
                self.operation_id.time_cycle or self.operation_id.time_cycle_manual
            )
        if self.operation_id.workcenter_id:
            self.workcenter_id = self.operation_id.workcenter_id
            if self.operation_id.workcenter_id.spinning_stage:
                self.stage = self.operation_id.workcenter_id.spinning_stage
