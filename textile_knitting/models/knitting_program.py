from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round, sql


class KnittingKnitStructure(models.Model):
    _name = 'knitting.knit.structure'
    _description = 'Knitting Knit Structure'
    _order = 'name'

    name = fields.Char(string='Knit Structure', required=True, translate=True)
    code = fields.Char(string='Code')
    active = fields.Boolean(default=True)


class KnittingProgram(models.Model):
    _name = 'knitting.program'
    _description = 'Knitting Programme'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Programme Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    date = fields.Date(
        string='Planned Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Greige Fabric',
        required=True,
        tracking=True,
        domain="[('material_type', '=', 'greige_fabric')]",
    )
    bom_id = fields.Many2one(
        'mrp.bom',
        string='Bill of Materials',
        domain="""[
            '&',
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
                '&',
                    '|', ('product_id', '=', product_id),
                         '&', ('product_tmpl_id.product_variant_ids', '=', product_id),
                              ('product_id', '=', False),
            ('type', '=', 'normal')
        ]""",
        tracking=True,
        help='Optional BoM to auto-fill and scale yarn requirements by Planned Quantity.',
    )
    fabric_composition = fields.Char(
        string='Composition',
        related='product_id.material_composition',
        readonly=True,
    )
    fabric_spec = fields.Char(
        string='Material Specification',
        related='product_id.material_spec',
        readonly=True,
    )
    knit_structure_id = fields.Many2one(
        'knitting.knit.structure',
        string='Knit Structure',
        tracking=True,
    )
    fabric_form = fields.Selection(
        selection=[
            ('tubular', 'Tubular'),
            ('open_width', 'Open Width'),
            ('piece', 'Piece / Trim'),
        ],
        string='Fabric Form',
        default='tubular',
        tracking=True,
    )
    target_gsm = fields.Float(string='Target GSM', tracking=True)
    target_width = fields.Float(
        string='Target Width (in)',
        tracking=True,
        help='Flat tube width in inches for Tubular fabric, or full open width for Open Width fabric.',
    )
    stitch_length = fields.Float(string='Stitch Length (mm)', tracking=True)
    machine_gauge = fields.Char(
        string='Gauge / Needles',
        related='machine_id.machine_gauge',
        readonly=True,
    )
    machine_diameter = fields.Char(
        string='Cylinder Diameter',
        related='machine_id.machine_diameter',
        readonly=True,
    )
    planned_qty = fields.Float(
        string='Planned Quantity',
        required=True,
        tracking=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        required=True,
    )
    expected_wastage_pct = fields.Float(
        string='Expected Wastage (%)',
        default=2.0,
        tracking=True,
        help='Expected knitting wastage percentage added on top of theoretical net yarn weight.',
    )
    estimated_fabric_weight = fields.Float(
        string='Estimated Fabric Weight (kg)',
        compute='_compute_estimated_fabric_weight',
        store=True,
        help='Planned fabric weight in kg, converted directly for weight UoMs or computed from GSM and width for length UoMs.',
    )
    knitting_type = fields.Selection(
        selection=[
            ('weft', 'Weft Knitting'),
            ('warp', 'Warp Knitting'),
        ],
        string='Knitting Type',
        default='weft',
        required=True,
        tracking=True,
    )
    machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        domain="[('is_knitting_machine', '=', True), ('knitting_type', '=', knitting_type)]",
        tracking=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        string='Primary Operator',
        tracking=True,
    )
    rpm = fields.Float(string='Target RPM', tracking=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('in_progress', 'In Progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    yarn_line_ids = fields.One2many(
        'knitting.program.line',
        'program_id',
        string='Yarn Requirements',
    )
    total_yarn_qty = fields.Float(
        string='Total Required Yarn',
        compute='_compute_total_yarn_qty',
        store=True,
    )
    notes = fields.Text(string='Notes')

    production_ids = fields.One2many(
        'mrp.production',
        'knitting_program_id',
        string='Knitting Orders',
    )
    production_count = fields.Integer(
        string='Knitting Orders Count',
        compute='_compute_production_count',
    )
    has_active_production = fields.Boolean(
        string='Has Active Knitting Order',
        compute='_compute_production_count',
    )
    produced_qty = fields.Float(
        string='Produced Quantity',
        compute='_compute_produced_qty',
    )

    has_yarn_shortage = fields.Boolean(
        string='Has Yarn Shortage',
        compute='_compute_has_yarn_shortage',
    )
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'knitting_program_id',
        string='Purchase Orders',
    )
    purchase_order_count = fields.Integer(
        string='Purchase Order Count',
        compute='_compute_purchase_order_count',
    )

    @api.depends('yarn_line_ids.shortage_qty')
    def _compute_has_yarn_shortage(self):
        for rec in self:
            rec.has_yarn_shortage = any(line.shortage_qty > 0 for line in rec.yarn_line_ids)

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for rec in self:
            rec.purchase_order_count = len(rec.purchase_order_ids)

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Orders'),
            'res_model': 'purchase.order',
            'domain': [('knitting_program_id', '=', self.id)],
        }

        if len(self.purchase_order_ids) == 1:
            action.update({'view_mode': 'form', 'res_id': self.purchase_order_ids.id})
        else:
            action.update({'view_mode': 'list,form'})
        return action

    def _compute_fabric_weight_kg(self):
        """Return planned fabric weight in kilograms, or 0.0 when weight cannot be derived."""
        self.ensure_one()
        if self.planned_qty <= 0 or not self.uom_id:
            return 0.0

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if kg_uom and self.uom_id._has_common_reference(kg_uom):
            return self.uom_id._compute_quantity(self.planned_qty, kg_uom, round=False)

        meter_uom = self.env.ref('uom.product_uom_meter', raise_if_not_found=False)
        if (
            meter_uom
            and self.uom_id._has_common_reference(meter_uom)
            and self.target_gsm > 0
            and self.target_width > 0
            and self.fabric_form != 'piece'
        ):
            length_m = self.uom_id._compute_quantity(self.planned_qty, meter_uom, round=False)
            width_factor = 2.0 if self.fabric_form == 'tubular' else 1.0
            width_m = self.target_width * 0.0254 * width_factor
            return (length_m * width_m * self.target_gsm) / 1000.0

        return 0.0

    @api.depends('planned_qty', 'uom_id', 'target_gsm', 'target_width', 'fabric_form')
    def _compute_estimated_fabric_weight(self):
        for rec in self:
            rec.estimated_fabric_weight = round(rec._compute_fabric_weight_kg(), 4)

    @api.depends('yarn_line_ids.required_qty')
    def _compute_total_yarn_qty(self):
        for rec in self:
            rec.total_yarn_qty = sum(rec.yarn_line_ids.mapped('required_qty'))

    @api.depends('production_ids', 'production_ids.state')
    def _compute_production_count(self):
        for rec in self:
            rec.production_count = len(rec.production_ids)
            rec.has_active_production = any(p.state != 'cancel' for p in rec.production_ids)

    @api.depends('production_ids.state', 'production_ids.qty_produced')
    def _compute_produced_qty(self):
        for rec in self:
            done_mos = rec.production_ids.filtered(lambda p: p.state == 'done')
            rec.produced_qty = sum(done_mos.mapped('qty_produced'))

    def action_create_knitting_order(self):
        self.ensure_one()
        if self.state != 'confirmed':
            raise UserError(_('Only confirmed knitting programmes can generate a Knitting Order.'))
        active_mos = self.production_ids.filtered(lambda p: p.state != 'cancel')
        if active_mos:
            raise UserError(_('An active Knitting Order already exists for this programme.'))

        mo_vals = {
            'product_id': self.product_id.id,
            'bom_id': self.bom_id.id,
            'product_qty': self.planned_qty,
            'uom_id': self.uom_id.id,
            'knitting_program_id': self.id,
            'knitting_type': self.knitting_type,
            'knitting_machine_id': self.machine_id.id,
            'operator_id': self.operator_id.id,
            'rpm': self.rpm,
            'knit_structure_id': self.knit_structure_id.id,
            'fabric_form': self.fabric_form,
            'target_gsm': self.target_gsm,
            'target_width': self.target_width,
            'stitch_length': self.stitch_length,
            'expected_wastage_pct': self.expected_wastage_pct,
            'production_type': 'knitting',
            'origin': self.name,
            'move_raw_ids': [
                fields.Command.create({
                    'product_id': line.yarn_product_id.id,
                    'product_uom_qty': line.required_qty,
                    'uom_id': line.uom_id.id,
                    'knitting_program_line_id': line.id,
                })
                for line in self.yarn_line_ids
            ],
        }
        production = self.env['mrp.production'].with_context(skip_compute_move_raw_ids=True).create(mo_vals)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Knitting Order'),
            'res_model': 'mrp.production',
            'res_id': production.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_knitting_orders(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Knitting Orders'),
            'res_model': 'mrp.production',
            'domain': [('knitting_program_id', '=', self.id)],
            'context': {'default_knitting_program_id': self.id, 'default_production_type': 'knitting'},
        }
        if len(self.production_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.production_ids.id,
            })
        else:
            action['view_mode'] = 'list,form'
        return action

    def _populate_yarn_lines_from_bom(self):
        """Auto-fill yarn requirement lines from bom_id with mix % and expected wastage."""
        self.ensure_one()
        if not self.bom_id or not self.product_id:
            return

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        qty = self.planned_qty if self.planned_qty > 0 else self.bom_id.product_qty
        if self.uom_id and self.bom_id.uom_id:
            if self.uom_id._has_common_reference(self.bom_id.uom_id):
                qty = self.uom_id._compute_quantity(qty, self.bom_id.uom_id, round=False)
            elif kg_uom and self.bom_id.uom_id._has_common_reference(kg_uom):
                fabric_weight_kg = self._compute_fabric_weight_kg()
                if fabric_weight_kg > 0:
                    qty = kg_uom._compute_quantity(fabric_weight_kg, self.bom_id.uom_id, round=False)

        _boms, lines_done = self.bom_id.explode(self.product_id, qty)
        raw_items = []
        total_weight_kg = 0.0
        for bom_line, line_data in lines_done:
            if bom_line.product_id.material_type != 'yarn':
                continue
            line_qty = line_data.get('qty', 0.0)
            if line_qty <= 0:
                continue
            line_kg = 0.0
            if kg_uom and bom_line.uom_id and bom_line.uom_id._has_common_reference(kg_uom):
                line_kg = bom_line.uom_id._compute_quantity(line_qty, kg_uom, round=False)
                total_weight_kg += line_kg
            raw_items.append((bom_line, line_qty, line_kg))

        if not raw_items:
            return

        wastage_factor = 1.0 + ((self.expected_wastage_pct or 0.0) / 100.0)
        total_raw_qty = sum(item[1] for item in raw_items)
        new_lines = []
        for bom_line, line_qty, line_kg in raw_items:
            if total_weight_kg > 0:
                yarn_pct = round((line_kg / total_weight_kg) * 100.0, 2)
            elif total_raw_qty > 0:
                yarn_pct = round((line_qty / total_raw_qty) * 100.0, 2)
            else:
                yarn_pct = 100.0
            gross_qty = (
                bom_line.uom_id.round(line_qty * wastage_factor)
                if bom_line.uom_id
                else float_round(line_qty * wastage_factor, precision_digits=4)
            )
            new_lines.append(fields.Command.create({
                'yarn_product_id': bom_line.product_id.id,
                'yarn_count': bom_line.product_id.material_spec,
                'yarn_pct': yarn_pct,
                'required_qty': gross_qty,
                'uom_id': bom_line.uom_id.id,
            }))

        self.yarn_line_ids = [fields.Command.clear()] + new_lines

    def _recompute_yarn_lines_from_specs(self):
        """Update line net and gross required quantities when fabric specs or wastage change."""
        self.ensure_one()
        fabric_weight_kg = self._compute_fabric_weight_kg()
        if fabric_weight_kg <= 0:
            return
        for line in self.yarn_line_ids:
            net_qty = line._compute_line_net_qty(fabric_weight_kg=fabric_weight_kg)
            line.net_yarn_qty = net_qty
            if net_qty > 0:
                line.required_qty = line._get_gross_required_qty(net_qty)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if not self.product_id:
            self.bom_id = False
            return
        self.uom_id = self.product_id.uom_id
        bom = self.env['mrp.bom']._bom_find(
            self.product_id,
            company_id=self.company_id.id,
            bom_type='normal',
        )[self.product_id]
        self.bom_id = bom
        if bom:
            if not self.planned_qty or self.planned_qty <= 0:
                self.planned_qty = bom.product_qty
                self.uom_id = bom.uom_id
            self._populate_yarn_lines_from_bom()

    @api.onchange('bom_id')
    def _onchange_bom_id(self):
        if not self.bom_id or not self.product_id:
            return
        if not self.planned_qty or self.planned_qty <= 0:
            self.planned_qty = self.bom_id.product_qty
            self.uom_id = self.bom_id.uom_id
        self._populate_yarn_lines_from_bom()

    @api.onchange('planned_qty', 'uom_id', 'expected_wastage_pct', 'target_gsm', 'target_width', 'fabric_form')
    def _onchange_planned_qty_bom(self):
        if self.state != 'draft':
            return
        if self.bom_id and self.product_id and self.planned_qty > 0:
            self._populate_yarn_lines_from_bom()
        else:
            self._recompute_yarn_lines_from_specs()

    @api.onchange('knitting_type')
    def _onchange_knitting_type(self):
        if self.machine_id and self.machine_id.knitting_type != self.knitting_type:
            self.machine_id = False

    @api.constrains('machine_id', 'knitting_type')
    def _check_knitting_machine(self):
        for rec in self:
            if not rec.machine_id:
                continue
            if not rec.machine_id.is_knitting_machine:
                raise ValidationError(_(
                    'Work center "%s" is not marked as a Knitting Machine.'
                ) % rec.machine_id.display_name)
            if rec.machine_id.knitting_type != rec.knitting_type:
                raise ValidationError(_(
                    'Machine "%s" is configured for %s and cannot be used for %s.'
                ) % (
                    rec.machine_id.display_name,
                    dict(rec.machine_id._fields['knitting_type'].selection).get(rec.machine_id.knitting_type),
                    dict(rec._fields['knitting_type'].selection).get(rec.knitting_type),
                ))

    @api.constrains('planned_qty')
    def _check_planned_qty(self):
        for rec in self:
            if rec.planned_qty <= 0:
                raise ValidationError(_('Planned quantity must be greater than zero.'))

    @api.constrains('rpm', 'target_gsm', 'target_width', 'stitch_length')
    def _check_technical_specs(self):
        for rec in self:
            if any(v < 0 for v in (rec.rpm, rec.target_gsm, rec.target_width, rec.stitch_length)):
                raise ValidationError(_('RPM, GSM, width, and stitch length cannot be negative.'))

    @api.constrains('expected_wastage_pct')
    def _check_expected_wastage_pct(self):
        for rec in self:
            if rec.expected_wastage_pct < 0 or rec.expected_wastage_pct >= 100:
                raise ValidationError(_('Expected wastage percentage must be at least 0% and less than 100%.'))

    @api.constrains('yarn_line_ids', 'yarn_line_ids.yarn_pct')
    def _check_total_yarn_pct(self):
        for rec in self:
            if rec.state != 'draft' or rec.estimated_fabric_weight <= 0 or not rec.yarn_line_ids:
                continue
            total_pct = sum(rec.yarn_line_ids.mapped('yarn_pct'))
            if total_pct > 100.0001:
                raise ValidationError(_(
                    'Total Yarn Mix %% (%.2f%%) cannot exceed 100%%.'
                ) % total_pct)

    @api.constrains('product_id', 'uom_id')
    def _check_uom_compatibility(self):
        for rec in self:
            if rec.product_id and rec.uom_id and not rec.uom_id._has_common_reference(rec.product_id.uom_id):
                raise ValidationError(_(
                    'Unit of Measure "%s" is incompatible with fabric "%s" (%s).'
                ) % (rec.uom_id.name, rec.product_id.display_name, rec.product_id.uom_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('knitting.program') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            if not rec.yarn_line_ids:
                raise UserError(_('Please add at least one yarn requirement line before confirming.'))

            shortage_lines = rec.yarn_line_ids.filtered(lambda l: l.shortage_qty > 0)
            if shortage_lines:
                # Avoid creating duplicate RFQs if an open PO already exists for this programme
                open_pos = rec.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
                if not open_pos:
                    created_pos = rec._create_shortage_purchase_orders(shortage_lines)
                    po_names = ', '.join(created_pos.mapped('name'))
                    rec.message_post(
                        body=_(
                            'Insufficient yarn stock detected upon confirmation. '
                            'Purchase Order(s) automatically created: %s'
                        ) % po_names
                    )
            rec.state = 'confirmed'

    def _create_shortage_purchase_orders(self, shortage_lines):
        """Create draft Purchase Orders grouped by vendor for yarn shortages."""
        self.ensure_one()
        vendor_lines = {}
        missing_vendor_yarns = []

        for line in shortage_lines:
            seller = line.yarn_product_id.seller_ids[:1]
            if not seller:
                missing_vendor_yarns.append(line.yarn_product_id.display_name)
                continue
            vendor_lines.setdefault(seller.partner_id, []).append((line, seller))

        if missing_vendor_yarns:
            raise UserError(_(
                'Cannot create Purchase Order automatically. Please set a Vendor on the Purchase tab for:\n- %s'
            ) % '\n- '.join(missing_vendor_yarns))

        created_pos = self.env['purchase.order']
        for vendor, items in vendor_lines.items():
            po_vals = {
                'partner_id': vendor.id,
                'origin': self.name,
                'knitting_program_id': self.id,
                'company_id': self.company_id.id,
                'order_line': [
                    fields.Command.create({
                        'product_id': line.yarn_product_id.id,
                        'name': line.yarn_product_id.display_name,
                        'product_qty': line.shortage_qty,
                        'uom_id': line.uom_id.id,
                        'price_unit': seller.price or line.yarn_product_id.standard_price,
                        'date_planned': fields.Datetime.now(),
                    })
                    for line, seller in items
                ],
            }
            created_pos |= self.env['purchase.order'].create(po_vals)
        return created_pos

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(_('Cannot cancel a completed knitting programme.'))
            active_mos = rec.production_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            if active_mos:
                raise UserError(_(
                    'Please cancel or complete the active Knitting Order(s) (%s) before cancelling this programme.'
                ) % ', '.join(active_mos.mapped('name')))
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec.state = 'draft'


class KnittingProgramLine(models.Model):
    _name = 'knitting.program.line'
    _description = 'Knitting Programme Yarn Requirement'

    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        required=True,
        ondelete='cascade',
    )
    yarn_product_id = fields.Many2one(
        'product.product',
        string='Yarn',
        required=True,
        domain="[('material_type', '=', 'yarn')]",
    )
    yarn_count = fields.Char(string='Yarn Count / Spec')
    yarn_pct = fields.Float(
        string='Yarn Mix (%)',
        default=100.0,
        help='Weight percentage share of this yarn in the knitted fabric (0-100%).',
    )
    net_yarn_qty = fields.Float(
        string='Net Yarn Qty',
        compute='_compute_net_yarn_qty',
        store=True,
        help='Theoretical yarn quantity before adding Expected Wastage %.',
    )
    required_qty = fields.Float(
        string='Required Quantity',
        required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        required=True,
    )
    preferred_lot_id = fields.Many2one(
        'stock.lot',
        string='Preferred Lot',
        domain="[('product_id', '=', yarn_product_id)]",
    )

    available_qty = fields.Float(
        string='Available Qty',
        related='yarn_product_id.qty_available',
        readonly=True,
    )
    shortage_qty = fields.Float(
        string='Shortage Qty',
        compute='_compute_shortage_qty',
    )

    def _auto_init(self):
        yarn_pct_exists = sql.column_exists(self.env.cr, self._table, 'yarn_pct')
        res = super()._auto_init()
        if not yarn_pct_exists:
            # Backfill legacy multi-line programmes proportionally instead of setting every line to 100%.
            self.env.cr.execute("""
                UPDATE knitting_program_line AS l
                SET yarn_pct = CASE
                    WHEN totals.line_count > 1 AND totals.total_qty > 0 THEN
                        TRUNC((l.required_qty / totals.total_qty * 100.0)::numeric, 2)::double precision
                    WHEN totals.line_count > 1 THEN
                        TRUNC((100.0 / totals.line_count)::numeric, 2)::double precision
                    ELSE 100.0
                END
                FROM (
                    SELECT program_id, COUNT(*) AS line_count, SUM(COALESCE(required_qty, 0)) AS total_qty
                    FROM knitting_program_line
                    GROUP BY program_id
                ) AS totals
                WHERE l.program_id = totals.program_id
            """)
        return res

    def _compute_line_net_qty(self, fabric_weight_kg=None):
        """Return theoretical net yarn quantity converted into this line's UoM."""
        self.ensure_one()
        if fabric_weight_kg is None:
            fabric_weight_kg = self.program_id._compute_fabric_weight_kg() if self.program_id else 0.0
        if fabric_weight_kg <= 0 or self.yarn_pct <= 0 or not self.uom_id:
            return 0.0

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if not kg_uom or not self.uom_id._has_common_reference(kg_uom):
            return 0.0

        net_kg = fabric_weight_kg * (self.yarn_pct / 100.0)
        net_qty = kg_uom._compute_quantity(net_kg, self.uom_id, round=False)
        return self.uom_id.round(net_qty)

    def _get_gross_required_qty(self, net_qty):
        """Return required yarn quantity including expected wastage allowance."""
        self.ensure_one()
        wastage_pct = self.program_id.expected_wastage_pct if self.program_id else 0.0
        gross_qty = net_qty * (1.0 + ((wastage_pct or 0.0) / 100.0))
        if self.uom_id:
            return self.uom_id.round(gross_qty)
        return float_round(gross_qty, precision_digits=4)

    def _update_qty_from_program_specs(self):
        for line in self:
            net_qty = line._compute_line_net_qty()
            line.net_yarn_qty = net_qty
            if net_qty > 0:
                line.required_qty = line._get_gross_required_qty(net_qty)

    @api.depends(
        'yarn_pct',
        'uom_id',
        'program_id.estimated_fabric_weight',
        'program_id.planned_qty',
        'program_id.uom_id',
        'program_id.target_gsm',
        'program_id.target_width',
        'program_id.fabric_form',
    )
    def _compute_net_yarn_qty(self):
        for line in self:
            line.net_yarn_qty = line._compute_line_net_qty()

    @api.depends('required_qty', 'available_qty')
    def _compute_shortage_qty(self):
        for line in self:
            diff = line.required_qty - line.available_qty
            line.shortage_qty = diff if diff > 0 else 0.0

    @api.constrains('yarn_pct')
    def _check_yarn_pct(self):
        for line in self:
            if line.yarn_pct < 0 or line.yarn_pct > 100:
                raise ValidationError(_('Yarn Mix % must be between 0% and 100%.'))

    @api.constrains('required_qty')
    def _check_required_qty(self):
        for line in self:
            if line.required_qty <= 0:
                raise ValidationError(_(
                    'Yarn required quantity must be greater than zero for %s.'
                ) % (line.yarn_product_id.display_name or _('selected yarn')))

    @api.constrains('yarn_product_id', 'uom_id')
    def _check_uom_compatibility(self):
        for line in self:
            if line.yarn_product_id and line.uom_id and not line.uom_id._has_common_reference(line.yarn_product_id.uom_id):
                raise ValidationError(_(
                    'Unit of Measure "%s" is incompatible with yarn "%s" (%s).'
                ) % (line.uom_id.name, line.yarn_product_id.display_name, line.yarn_product_id.uom_id.name))

    def _non_weight_uom_warning(self):
        self.ensure_one()
        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        fabric_weight = self.program_id._compute_fabric_weight_kg() if self.program_id else 0.0
        if (
            fabric_weight > 0
            and self.uom_id
            and kg_uom
            and not self.uom_id._has_common_reference(kg_uom)
        ):
            return {
                'warning': {
                    'title': _('Manual Yarn Quantity Needed'),
                    'message': _(
                        'Yarn "%s" uses Unit of Measure "%s", which cannot be auto-converted from kg. '
                        'Change the yarn product UoM to kg/g for weight-based calculation, or enter Required Quantity manually.'
                    ) % (self.yarn_product_id.display_name or _('selected yarn'), self.uom_id.name),
                }
            }
        return None

    @api.onchange('yarn_product_id')
    def _onchange_yarn_product_id(self):
        if self.yarn_product_id:
            self.yarn_count = self.yarn_product_id.material_spec
            self.uom_id = self.yarn_product_id.uom_id
            self._update_qty_from_program_specs()
            return self._non_weight_uom_warning()

    @api.onchange('yarn_pct', 'uom_id')
    def _onchange_yarn_pct_uom(self):
        self._update_qty_from_program_specs()
        return self._non_weight_uom_warning()

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
    )