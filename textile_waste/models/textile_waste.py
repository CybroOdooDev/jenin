from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class TextileWaste(models.Model):
    """Unified waste entry tracking generation, stock movement, and final handling."""

    _name = 'textile.waste'
    _description = 'Textile Waste Record'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, name desc'
    _check_company_auto = True

    name = fields.Char(
        string='Waste Reference',
        default='New',
        copy=False,
        readonly=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='company_id.currency_id',
    )
    date = fields.Date(
        string='Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
        index=True,
    )
    stage = fields.Selection(
        selection=[
            ('incoming', 'Incoming / Store'),
            ('spinning', 'Spinning'),
            ('weaving', 'Weaving'),
            ('knitting', 'Knitting'),
            ('dyeing', 'Dyeing / Lab'),
            ('qc', 'Quality / Rejection'),
            ('general', 'General'),
        ],
        string='Process Stage',
        default='general',
        required=True,
        tracking=True,
        index=True,
    )
    production_id = fields.Many2one(
        comodel_name='mrp.production',
        string='Manufacturing Order',
        ondelete='set null',
        index=True,
        tracking=True,
        check_company=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Transfer / Receipt',
        ondelete='set null',
        index=True,
        tracking=True,
        check_company=True,
    )
    workcenter_id = fields.Many2one(
        comodel_name='mrp.workcenter',
        string='Work Center / Machine',
        ondelete='set null',
        tracking=True,
        check_company=True,
    )
    operator_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Operator',
        ondelete='set null',
        check_company=True,
    )
    responsible_id = fields.Many2one(
        comodel_name='res.users',
        string='Responsible',
        default=lambda self: self.env.user,
        tracking=True,
        check_company=True,
    )
    source_model = fields.Char(string='Source Model', readonly=True, copy=False)
    source_res_id = fields.Integer(string='Source Record ID', readonly=True, copy=False)
    source_ref = fields.Char(string='Source Document', readonly=True, copy=False)

    waste_type = fields.Selection(
        selection=[
            ('usable', 'Usable / Recyclable'),
            ('saleable', 'Saleable Scrap / Seconds'),
            ('disposal', 'Non-Recoverable / Disposal'),
        ],
        string='Waste Type',
        default='saleable',
        required=True,
        tracking=True,
        index=True,
    )
    reason_id = fields.Many2one(
        comodel_name='textile.waste.reason',
        string='Waste Reason',
        tracking=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Waste Product',
        required=True,
        domain="[('type', '=', 'consu')]",
        tracking=True,
        check_company=True,
        help='Product or material recorded as waste (can be a dedicated waste product or the rejected material itself).',
    )
    source_product_id = fields.Many2one(
        comodel_name='product.product',
        string='Origin Material / Product',
        tracking=True,
        check_company=True,
        help='Original input or manufactured product from which this waste originated.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        domain="[('product_id', '=', product_id)]",
        tracking=True,
        check_company=True,
    )
    quantity = fields.Float(
        string='Quantity',
        digits='Product Unit of Measure',
        required=True,
        tracking=True,
    )
    uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='Unit',
        related='product_id.uom_id',
        store=True,
        readonly=True,
    )
    estimated_value = fields.Monetary(
        string='Estimated Value',
        currency_field='currency_id',
        tracking=True,
    )
    notes = fields.Text(string='Notes')

    stock_mode = fields.Selection(
        selection=[
            ('store', 'Move / Receive into Waste Store'),
            ('scrap', 'Write Off to Scrap Location'),
            ('none', 'Record Only (No Stock Move)'),
        ],
        string='Stock Handling',
        default='store',
        required=True,
        tracking=True,
    )
    source_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Source Location',
        domain="[('usage', 'in', ('internal', 'production', 'inventory')), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
        help='Where the waste comes from (Production virtual location for newly generated process waste, or an internal location for existing rejected stock).',
    )
    dest_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Destination Location',
        domain="[('usage', 'in', ('internal', 'inventory')), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
        help='Waste Store location for usable/saleable waste, or Scrap location for disposal.',
    )
    stock_move_id = fields.Many2one(
        comodel_name='stock.move',
        string='Stock Move',
        readonly=True,
        copy=False,
    )
    scrap_move_id = fields.Many2one(
        comodel_name='stock.move',
        string='Scrap Move',
        readonly=True,
        copy=False,
    )

    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('handled', 'Handled'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
        index=True,
    )
    handling_method = fields.Selection(
        selection=[
            ('reuse', 'Reused in Production'),
            ('recycle', 'Sent for Recycling / Reprocessing'),
            ('sell', 'Sold to Waste / Seconds Buyer'),
            ('return', 'Returned to Vendor'),
            ('etp_destroy', 'Destroyed / ETP / Incinerated'),
            ('scrap_writeoff', 'Written Off as Scrap'),
        ],
        string='Handling Method',
        copy=False,
        tracking=True,
    )
    handling_partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Buyer / Disposal Partner',
        copy=False,
        tracking=True,
        check_company=True,
    )
    handling_date = fields.Date(
        string='Handled Date',
        copy=False,
        tracking=True,
    )
    handling_reference = fields.Char(
        string='Sale / Gate Pass / Manifest Ref',
        copy=False,
        tracking=True,
    )
    recovered_amount = fields.Monetary(
        string='Recovered Amount',
        currency_field='currency_id',
        copy=False,
        tracking=True,
    )
    handling_notes = fields.Text(string='Handling Notes', copy=False)
    handled_by = fields.Many2one(
        comodel_name='res.users',
        string='Handled By',
        readonly=True,
        copy=False,
        tracking=True,
    )
    handled_on = fields.Datetime(
        string='Handled On',
        readonly=True,
        copy=False,
        tracking=True,
    )

    @api.constrains('quantity')
    def _check_positive_quantity(self):
        for rec in self:
            if rec.quantity <= 0:
                raise ValidationError(self.env._('Waste quantity must be greater than zero.'))

    @api.onchange('reason_id')
    def _onchange_reason_id(self):
        if self.reason_id and self.state == 'draft':
            self.waste_type = self.reason_id.default_waste_type

    @api.onchange('waste_type')
    def _onchange_waste_type(self):
        if self.state != 'draft':
            return
        if self.waste_type == 'disposal':
            self.stock_mode = 'scrap'
        else:
            self.stock_mode = 'store'
        self._apply_default_locations()

    @api.onchange('stock_mode', 'product_id', 'production_id', 'picking_id')
    def _onchange_stock_inputs(self):
        if self.state == 'draft':
            self._apply_default_locations()

    def _get_default_locations(self):
        """Resolve default source and destination locations for the current waste setup."""
        self.ensure_one()
        company = self.company_id or self.env.company
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', company.id)], limit=1,
        )
        prod_loc = (
            self.product_id.with_company(company).property_stock_production
            if self.product_id else False
        ) or self.env['stock.location'].search([
            ('usage', '=', 'production'),
            '|', ('company_id', '=', False), ('company_id', '=', company.id),
        ], limit=1)

        if self.stock_mode == 'none':
            return False, False

        if self.stock_mode == 'scrap':
            dest_loc = company.scrap_location_id
            if self.source_location_id:
                src_loc = self.source_location_id
            elif self.picking_id and self.picking_id.location_dest_id.usage == 'internal':
                src_loc = self.picking_id.location_dest_id
            elif self.production_id:
                src_loc = (
                    self.production_id.location_dest_id
                    if self.production_id.state == 'done'
                    else self.production_id.location_src_id
                )
            else:
                src_loc = warehouse.lot_stock_id or prod_loc
            return src_loc, dest_loc

        dest_loc = company.textile_waste_location_id or warehouse.lot_stock_id
        if self.source_location_id:
            src_loc = self.source_location_id
        elif self.lot_id and self.lot_id.product_id == self.product_id:
            rejected_loc = getattr(company, 'textile_rejected_location_id', False)
            if rejected_loc:
                avail = self.env['stock.quant']._get_available_quantity(
                    self.product_id, rejected_loc, lot_id=self.lot_id, strict=True,
                )
                src_loc = rejected_loc if avail > 0 else prod_loc
            else:
                src_loc = prod_loc
        else:
            src_loc = prod_loc
        return src_loc, dest_loc

    def _apply_default_locations(self):
        for rec in self:
            src_loc, dest_loc = rec._get_default_locations()
            if rec.stock_mode == 'none':
                rec.source_location_id = False
                rec.dest_location_id = False
            else:
                if not rec.source_location_id or rec.stock_mode == 'store':
                    rec.source_location_id = src_loc
                rec.dest_location_id = dest_loc

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = Sequence.next_by_code('textile.waste') or 'New'
            if vals.get('production_id') and not vals.get('company_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                if mo.company_id:
                    vals['company_id'] = mo.company_id.id
            elif vals.get('picking_id') and not vals.get('company_id'):
                picking = self.env['stock.picking'].browse(vals['picking_id'])
                if picking.company_id:
                    vals['company_id'] = picking.company_id.id
            if vals.get('waste_type') == 'disposal' and 'stock_mode' not in vals:
                vals['stock_mode'] = 'scrap'
        records = super().create(vals_list)
        for rec in records:
            if rec.stock_mode != 'none' and (not rec.source_location_id or not rec.dest_location_id):
                src_loc, dest_loc = rec._get_default_locations()
                rec.write({
                    'source_location_id': rec.source_location_id.id or (src_loc.id if src_loc else False),
                    'dest_location_id': rec.dest_location_id.id or (dest_loc.id if dest_loc else False),
                })
        return records

    def unlink(self):
        for rec in self:
            if rec.state in ('confirmed', 'handled'):
                raise UserError(self.env._(
                    'Waste record %s cannot be deleted after confirmation.', rec.name,
                ))
        return super().unlink()

    def _execute_stock_move(self, src_loc, dest_loc, is_scrap=False):
        """Create and complete the inventory or scrap stock move for this waste record."""
        self.ensure_one()
        company = self.company_id or self.env.company
        if self.product_id.type != 'consu':
            raise UserError(self.env._(
                'Product %s is not a storable/goods item. Switch Stock Handling to "Record Only".',
                self.product_id.display_name,
            ))
        if self.product_id.tracking in ('lot', 'serial') and not self.lot_id:
            raise UserError(self.env._(
                'Select a Lot / Batch for tracked product %s before moving stock.',
                self.product_id.display_name,
            ))
        if not src_loc or not dest_loc:
            raise UserError(self.env._(
                'Both Source Location and Destination Location are required for stock movement.',
            ))
        if src_loc == dest_loc:
            raise UserError(self.env._(
                'Source and Destination locations must be different on waste %s.',
                self.name,
            ))

        if src_loc.usage == 'internal' and self.product_id.is_storable:
            avail = self.env['stock.quant']._get_available_quantity(
                self.product_id,
                src_loc,
                lot_id=self.lot_id if self.lot_id else None,
                strict=True,
            )
            qty_in_product_uom = self.uom_id._compute_quantity(self.quantity, self.product_id.uom_id)
            if self.product_id.uom_id.compare(avail, qty_in_product_uom) < 0:
                raise UserError(self.env._(
                    'Insufficient stock of %(product)s at %(loc)s (Available: %(avail).2f, Required: %(req).2f). '
                    'Use a Production source location for newly generated process waste, or choose "Record Only".',
                    product=self.product_id.display_name,
                    loc=src_loc.complete_name,
                    avail=avail,
                    req=qty_in_product_uom,
                ))

        move_vals = {
            'product_id': self.product_id.id,
            'product_uom_qty': self.quantity,
            'uom_id': self.uom_id.id,
            'location_id': src_loc.id,
            'location_dest_id': dest_loc.id,
            'origin': self.name,
            'reference': self.name,
            'company_id': company.id,
        }
        if is_scrap:
            move_vals['is_scrap'] = True
            if self.production_id:
                move_vals['production_id'] = self.production_id.id
            if self.picking_id:
                move_vals['picking_id'] = self.picking_id.id

        move = self.env['stock.move'].sudo().create(move_vals)
        if not is_scrap:
            move._action_confirm()
        move.move_line_ids.unlink()
        self.env['stock.move.line'].sudo().create({
            'move_id': move.id,
            'product_id': self.product_id.id,
            'uom_id': self.uom_id.id,
            'location_id': src_loc.id,
            'location_dest_id': dest_loc.id,
            'lot_id': self.lot_id.id if self.lot_id else False,
            'quantity': self.quantity,
            'picked': True,
            'company_id': company.id,
        })
        if is_scrap:
            move._action_scrap()
        else:
            move._action_done()
        return move

    def action_confirm(self):
        """Confirm waste record and perform configured Waste Store or Scrap stock movement."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(self.env._('Only Draft waste records can be confirmed.'))
            vals = {'state': 'confirmed'}
            if rec.stock_mode != 'none':
                src_loc, dest_loc = rec._get_default_locations()
                src_loc = rec.source_location_id or src_loc
                dest_loc = rec.dest_location_id or dest_loc
                is_scrap = rec.stock_mode == 'scrap'
                move = rec._execute_stock_move(src_loc, dest_loc, is_scrap=is_scrap)
                vals.update({
                    'source_location_id': src_loc.id,
                    'dest_location_id': dest_loc.id,
                    'stock_move_id': move.id,
                })
                if is_scrap:
                    vals['scrap_move_id'] = move.id
                    if not rec.handling_method:
                        vals['handling_method'] = 'scrap_writeoff'
            rec.write(vals)
            rec.message_post(body=self.env._(
                'Waste %(name)s confirmed (%(qty).2f %(uom)s).',
                name=rec.name,
                qty=rec.quantity,
                uom=rec.uom_id.name or '',
            ))

    def action_scrap_from_store(self):
        """Write off stored usable/saleable waste from Waste Store to Scrap Location."""
        for rec in self:
            if rec.state != 'confirmed' or rec.stock_mode != 'store':
                raise UserError(self.env._(
                    'Only Confirmed waste in Waste Store can be scrapped from store.',
                ))
            if rec.scrap_move_id:
                raise UserError(self.env._('Waste %s has already been scrapped.', rec.name))
            company = rec.company_id or self.env.company
            scrap_loc = company.scrap_location_id
            if not scrap_loc:
                raise UserError(self.env._('No Scrap Location configured for company %s.', company.display_name))
            move = rec._execute_stock_move(rec.dest_location_id, scrap_loc, is_scrap=True)
            rec.write({
                'scrap_move_id': move.id,
                'handling_method': 'scrap_writeoff',
                'handling_date': rec.handling_date or fields.Date.context_today(rec),
                'handled_by': self.env.user.id,
                'handled_on': fields.Datetime.now(),
                'state': 'handled',
            })
            rec.message_post(body=self.env._(
                'Stored waste scrapped from %(src)s to %(dest)s.',
                src=rec.dest_location_id.complete_name,
                dest=scrap_loc.complete_name,
            ))

    def action_mark_handled(self):
        """Close the waste record after documenting how the waste was handled."""
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(self.env._('Confirm waste %s before marking it Handled.', rec.name))
            if not rec.handling_method:
                raise UserError(self.env._(
                    'Select a Handling Method before closing waste %s.', rec.name,
                ))
            rec.write({
                'state': 'handled',
                'handling_date': rec.handling_date or fields.Date.context_today(rec),
                'handled_by': self.env.user.id,
                'handled_on': fields.Datetime.now(),
            })
            method_label = dict(rec._fields['handling_method'].selection).get(
                rec.handling_method, rec.handling_method,
            )
            rec.message_post(body=self.env._(
                'Waste handled by %(user)s (Method: %(method)s).',
                user=self.env.user.display_name,
                method=method_label,
            ))

    def action_cancel(self):
        for rec in self:
            if rec.state == 'handled':
                raise UserError(self.env._('Handled waste records cannot be cancelled.'))
            if rec.stock_move_id or rec.scrap_move_id:
                raise UserError(self.env._(
                    'Waste %s already posted a stock move and cannot be cancelled.', rec.name,
                ))
            rec.state = 'cancelled'

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(self.env._('Only Cancelled waste records can be reset to Draft.'))
            rec.state = 'draft'

    def action_view_stock_moves(self):
        self.ensure_one()
        move_ids = (self.stock_move_id | self.scrap_move_id).ids
        action = {
            'name': self.env._('Waste Stock Moves'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', move_ids)],
        }
        if len(move_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = move_ids[0]
        return action

    @api.model
    def _create_from_source(self, source_model, source_res_id, vals):
        """Create or update a draft waste record linked to an operational source."""
        existing = self.sudo().search([
            ('source_model', '=', source_model),
            ('source_res_id', '=', source_res_id),
            ('state', '!=', 'cancelled'),
        ], limit=1)
        if existing:
            if existing.state == 'draft':
                update_vals = {}
                for fname in ('quantity', 'workcenter_id', 'operator_id', 'notes', 'date'):
                    if fname in vals:
                        update_vals[fname] = vals[fname]
                if update_vals:
                    existing.write(update_vals)
            return existing
        create_vals = dict(vals, source_model=source_model, source_res_id=source_res_id)
        return self.sudo().create(create_vals)
