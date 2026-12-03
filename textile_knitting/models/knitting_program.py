from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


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
    target_width = fields.Float(string='Target Width (in)', tracking=True)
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
        """Auto-fill yarn requirement lines from bom_id scaled to planned_qty."""
        self.ensure_one()
        if not self.bom_id or not self.product_id:
            return
        qty = self.planned_qty if self.planned_qty > 0 else self.bom_id.product_qty
        if self.uom_id and self.bom_id.uom_id and self.uom_id._has_common_reference(self.bom_id.uom_id):
            qty = self.uom_id._compute_quantity(qty, self.bom_id.uom_id, round=False)
        _boms, lines_done = self.bom_id.explode(self.product_id, qty)
        new_lines = []
        for bom_line, line_data in lines_done:
            if bom_line.product_id.material_type != 'yarn':
                continue
            line_qty = line_data.get('qty', 0.0)
            if line_qty <= 0:
                continue
            new_lines.append(fields.Command.create({
                'yarn_product_id': bom_line.product_id.id,
                'yarn_count': bom_line.product_id.material_spec,
                'required_qty': line_qty,
                'uom_id': bom_line.uom_id.id,
            }))
        if new_lines:
            self.yarn_line_ids = [fields.Command.clear()] + new_lines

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

    @api.onchange('planned_qty', 'uom_id')
    def _onchange_planned_qty_bom(self):
        if self.state == 'draft' and self.bom_id and self.product_id and self.planned_qty > 0:
            self._populate_yarn_lines_from_bom()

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
            # rec._check_yarn_availability()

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



    # def _check_yarn_availability(self):
    #     self.ensure_one()
    #     shortages = []
    #     for line in self.yarn_line_ids:
    #         if line.required_qty <= 0:
    #             raise ValidationError(_('Yarn required quantity must be greater than zero for %s.') % line.yarn_product_id.display_name)
    #         available_qty = line.yarn_product_id.qty_available
    #         if available_qty < line.required_qty:
    #             shortages.append(
    #                 _('- %s: Required %s %s, Available %s %s')
    #                 % (
    #                     line.yarn_product_id.display_name,
    #                     line.required_qty,
    #                     line.uom_id.name,
    #                     available_qty,
    #                     line.uom_id.name,
    #                 )
    #             )
    #     if shortages:
    #         raise UserError(_('Insufficient yarn stock to confirm programme:\n%s') % '\n'.join(shortages))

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

    @api.depends('required_qty', 'available_qty')
    def _compute_shortage_qty(self):
        for line in self:
            diff = line.required_qty - line.available_qty
            line.shortage_qty = diff if diff > 0 else 0.0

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

    @api.onchange('yarn_product_id')
    def _onchange_yarn_product_id(self):
        if self.yarn_product_id:
            self.yarn_count = self.yarn_product_id.material_spec
            self.uom_id = self.yarn_product_id.uom_id

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
    )