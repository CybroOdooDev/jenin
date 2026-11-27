# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError, ValidationError


class TextileMaterialQC(models.Model):
    _name = 'textile.material.qc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Material Quality Check'
    _order = 'id desc'

    name = fields.Char(
        string='QC Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    picking_id = fields.Many2one(
        'stock.picking',
        string='Source Receipt',
        required=True,
        readonly=True,
        ondelete='restrict',
        check_company=True,
    )
    purchase_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        related='picking_id.purchase_id',
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        related='picking_id.partner_id',
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='picking_id.company_id',
        store=True,
        readonly=True,
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Warehouse',
        related='picking_id.picking_type_id.warehouse_id',
        store=True,
        readonly=True,
    )
    qc_location_id = fields.Many2one(
        'stock.location',
        string='Quality Check Centre',
        required=True,
        readonly=True,
        check_company=True,
    )
    dest_location_id = fields.Many2one(
        'stock.location',
        string='Inventory Location',
        required=True,
        check_company=True,
        domain="[('usage', '=', 'internal'), ('company_id', 'in', (company_id, False))]",
        help='Destination inventory location where QC-passed materials will be stored.',
    )
    inspector_id = fields.Many2one(
        'res.users',
        string='Inspector',
        tracking=True,
        check_company=True,
    )
    inspection_date = fields.Datetime(string='Inspection Date', readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ('pending', 'Pending Inspection'),
            ('done', 'Completed'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        default='pending',
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    result = fields.Selection(
        selection=[
            ('pending', 'Pending'),
            ('passed', 'All Passed'),
            ('partial', 'Partial Pass / Return'),
            ('failed', 'All Failed'),
        ],
        string='QC Result',
        compute='_compute_result',
        store=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        'textile.material.qc.line',
        'qc_id',
        string='Inspection Lines',
    )
    pass_picking_id = fields.Many2one(
        'stock.picking',
        string='Inventory Transfer',
        readonly=True,
        copy=False,
    )
    return_picking_id = fields.Many2one(
        'stock.picking',
        string='Vendor Return',
        readonly=True,
        copy=False,
    )
    return_picking_state = fields.Selection(
        related='return_picking_id.state',
        string='Return Status',
        readonly=True,
    )
    notes = fields.Text(string='Inspection Notes')

    @api.depends('state', 'line_ids.passed_qty', 'line_ids.failed_qty')
    def _compute_result(self):
        for qc in self:
            if qc.state != 'done' or not qc.line_ids:
                qc.result = 'pending'
                continue
            has_passed = any(
                qc_line.uom_id.compare(qc_line.passed_qty, 0.0) > 0 for qc_line in qc.line_ids
            )
            has_failed = any(
                qc_line.uom_id.compare(qc_line.failed_qty, 0.0) > 0 for qc_line in qc.line_ids
            )
            if has_passed and has_failed:
                qc.result = 'partial'
            elif has_passed:
                qc.result = 'passed'
            elif has_failed:
                qc.result = 'failed'
            else:
                qc.result = 'pending'

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = Sequence.next_by_code('textile.material.qc') or _('New')
        return super().create(vals_list)

    @api.model
    def _create_from_picking(self, picking):
        """Build a pending Material QC inspection record from a validated incoming receipt."""
        picking.ensure_one()
        warehouse = picking.picking_type_id.warehouse_id
        if warehouse:
            warehouse._ensure_material_qc_setup()
        qc_loc = picking.location_dest_id
        dest_loc = warehouse.lot_stock_id if warehouse else qc_loc

        line_vals = []
        done_moves = picking.move_ids.filtered(
            lambda m: m.state == 'done' and not m.uom_id.is_zero(m.quantity)
        )
        for move in done_moves:
            if move.product_id.tracking in ('lot', 'serial') and move.move_line_ids:
                for ml in move.move_line_ids.filtered(lambda l: not l.uom_id.is_zero(l.quantity)):
                    line_vals.append({
                        'move_id': move.id,
                        'product_id': ml.product_id.id,
                        'lot_id': ml.lot_id.id,
                        'uom_id': ml.uom_id.id,
                        'received_qty': ml.quantity,
                        'passed_qty': ml.quantity,
                        'failed_qty': 0.0,
                    })
            else:
                line_vals.append({
                    'move_id': move.id,
                    'product_id': move.product_id.id,
                    'lot_id': False,
                    'uom_id': move.uom_id.id,
                    'received_qty': move.quantity,
                    'passed_qty': move.quantity,
                    'failed_qty': 0.0,
                })

        if not line_vals:
            return self.browse()

        return self.create({
            'picking_id': picking.id,
            'qc_location_id': qc_loc.id,
            'dest_location_id': dest_loc.id,
            'line_ids': [Command.create(vals) for vals in line_vals],
        })

    def action_pass_all(self):
        for qc in self:
            if qc.state != 'pending':
                continue
            for line in qc.line_ids:
                line.write({'passed_qty': line.received_qty, 'failed_qty': 0.0})

    def action_fail_all(self):
        for qc in self:
            if qc.state != 'pending':
                continue
            for line in qc.line_ids:
                line.write({'passed_qty': 0.0, 'failed_qty': line.received_qty})

    def action_cancel(self):
        for qc in self:
            if qc.state == 'done':
                raise UserError(_('Completed quality checks cannot be cancelled.'))
            qc.state = 'cancel'

    def _create_transfer_picking(self, picking_vals, grouped_qc_lines, qty_field, is_return=False):
        """Create and reserve a stock.picking for passed (internal) or failed (return) QC lines."""
        Picking = self.env['stock.picking']
        Move = self.env['stock.move']

        picking = Picking.create(picking_vals)
        move_qc_pairs = []
        for orig_move, qc_lines in grouped_qc_lines.items():
            total_qty = sum(
                qc_line.uom_id._compute_quantity(getattr(qc_line, qty_field), orig_move.uom_id, rounding_method='HALF-UP')
                for qc_line in qc_lines
            )
            if orig_move.uom_id.is_zero(total_qty):
                continue

            move_vals = {
                'product_id': orig_move.product_id.id,
                'product_uom_qty': total_qty,
                'uom_id': orig_move.uom_id.id,
                'picking_id': picking.id,
                'picking_type_id': picking.picking_type_id.id,
                'location_id': picking.location_id.id,
                'location_dest_id': picking.location_dest_id.id,
                'company_id': picking.company_id.id,
                'partner_id': picking.partner_id.id if is_return else False,
                'procure_method': 'make_to_stock',
                'move_orig_ids': [Command.link(orig_move.id)],
                'origin': picking.origin,
                'reference_ids': [Command.set(orig_move.reference_ids.ids)],
            }
            if is_return:
                move_vals.update({
                    'purchase_line_id': orig_move.purchase_line_id.id,
                    'origin_returned_move_id': orig_move.id,
                    'to_refund': True,
                })
            move = Move.create(move_vals)
            move_qc_pairs.append((move, qc_lines))

        if not picking.move_ids:
            picking.unlink()
            return Picking

        picking.action_confirm()

        # Reserve exact quantities/lots specified on the QC lines
        for move, qc_lines in move_qc_pairs:
            move._do_unreserve()
            if move.product_id.is_storable:
                for qc_line in qc_lines:
                    qty = getattr(qc_line, qty_field)
                    if qc_line.uom_id.is_zero(qty):
                        continue
                    need = qc_line.uom_id._compute_quantity(qty, move.product_id.uom_id, rounding_method='HALF-UP')
                    taken = move._update_reserved_quantity(
                        need,
                        picking.location_id,
                        lot_id=qc_line.lot_id or None,
                        strict=bool(qc_line.lot_id),
                    )
                    if move.product_id.uom_id.compare(taken, need) < 0:
                        raise UserError(_(
                            'Insufficient stock in %s for "%s"%s to process Quality Check %s.',
                            picking.location_id.display_name,
                            move.product_id.display_name,
                            f' (Lot {qc_line.lot_id.name})' if qc_line.lot_id else '',
                            self.name,
                        ))
                move.state = 'assigned'
            else:
                move._action_assign()
                move.quantity = move.product_uom_qty

        return picking

    def action_validate_qc(self):
        """Validate QC: move passed qty to inventory and prepare vendor return for failed qty."""
        for qc in self:
            if qc.state != 'pending':
                continue
            if not qc.line_ids:
                raise UserError(_('There are no inspection lines to validate.'))

            qc.line_ids._check_quantities()

            warehouse = qc.warehouse_id
            if warehouse:
                warehouse._ensure_material_qc_setup()

            passed_groups = defaultdict(list)
            failed_groups = defaultdict(list)
            for line in qc.line_ids:
                if line.uom_id.compare(line.passed_qty, 0.0) > 0:
                    passed_groups[line.move_id].append(line)
                if line.uom_id.compare(line.failed_qty, 0.0) > 0:
                    failed_groups[line.move_id].append(line)

            if not passed_groups and not failed_groups:
                raise UserError(_('Please enter Passed or Failed quantities before validating.'))

            if passed_groups:
                transfer_type = warehouse.material_qc_transfer_type_id if warehouse else False
                if not transfer_type:
                    transfer_type = self.env['stock.picking.type'].search([
                        ('code', '=', 'internal'),
                        ('company_id', '=', qc.company_id.id),
                    ], limit=1)
                pass_picking = qc._create_transfer_picking(
                    {
                        'picking_type_id': transfer_type.id,
                        'location_id': qc.qc_location_id.id,
                        'location_dest_id': qc.dest_location_id.id,
                        'partner_id': qc.partner_id.id,
                        'origin': f"{qc.name} ({qc.picking_id.name})",
                        'company_id': qc.company_id.id,
                    },
                    passed_groups,
                    'passed_qty',
                    is_return=False,
                )
                if pass_picking:
                    pass_picking.move_ids.write({'picked': True})
                    pass_picking.move_line_ids.write({'picked': True})
                    pass_picking.with_context(skip_backorder=True).button_validate()
                    qc.pass_picking_id = pass_picking

            if failed_groups:
                return_type = (
                    qc.picking_id.picking_type_id.return_picking_type_id
                    or (warehouse.out_type_id if warehouse else False)
                )
                if not return_type:
                    return_type = self.env['stock.picking.type'].search([
                        ('code', '=', 'outgoing'),
                        ('company_id', '=', qc.company_id.id),
                    ], limit=1)
                return_picking = qc._create_transfer_picking(
                    {
                        'picking_type_id': return_type.id,
                        'location_id': qc.qc_location_id.id,
                        'location_dest_id': qc.picking_id.location_id.id,
                        'partner_id': qc.partner_id.id,
                        'return_id': qc.picking_id.id,
                        'origin': _("QC Return: %s (%s)", qc.name, qc.picking_id.name),
                        'company_id': qc.company_id.id,
                        'transporter_id': qc.picking_id.transporter_id.id,
                    },
                    failed_groups,
                    'failed_qty',
                    is_return=True,
                )
                if return_picking:
                    qc.return_picking_id = return_picking

            qc.write({
                'state': 'done',
                'inspector_id': qc.inspector_id.id or self.env.user.id,
                'inspection_date': fields.Datetime.now(),
            })

            summary_parts = []
            if qc.pass_picking_id:
                summary_parts.append(_('Passed items moved to Inventory via %s', qc.pass_picking_id._get_html_link()))
            if qc.return_picking_id:
                summary_parts.append(_('Failed items queued for Vendor Return via %s', qc.return_picking_id._get_html_link()))
            if summary_parts:
                msg = '<br/>'.join(summary_parts)
                qc.message_post(body=msg)
                if qc.purchase_id:
                    qc.purchase_id.message_post(
                        body=_('Quality Check %s completed:<br/>%s', qc._get_html_link(), msg)
                    )
        return True

    def action_complete_return(self):
        """Validate the generated Vendor Return picking from the QC form."""
        for qc in self:
            ret = qc.return_picking_id
            if not ret:
                raise UserError(_('There is no return transfer linked to this quality check.'))
            if ret.state == 'done':
                continue
            if ret.state == 'cancel':
                raise UserError(_('The linked return transfer %s is cancelled.', ret.name))
            for move in ret.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                if move.uom_id.is_zero(move.quantity):
                    move.quantity = move.product_uom_qty
                move.picked = True
            ret.move_line_ids.write({'picked': True})
            res = ret.with_context(skip_backorder=True).button_validate()
            if isinstance(res, dict):
                return res
        return True

    def action_view_source_picking(self):
        self.ensure_one()
        return {
            'name': _('Source Receipt'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_id.id,
        }

    def action_view_purchase_order(self):
        self.ensure_one()
        return {
            'name': _('Purchase Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order',
            'view_mode': 'form',
            'res_id': self.purchase_id.id,
        }

    def action_view_pass_picking(self):
        self.ensure_one()
        return {
            'name': _('Inventory Transfer'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.pass_picking_id.id,
        }

    def action_view_return_picking(self):
        self.ensure_one()
        return {
            'name': _('Vendor Return'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.return_picking_id.id,
        }


class TextileMaterialQCLine(models.Model):
    _name = 'textile.material.qc.line'
    _description = 'Material Quality Check Line'
    _order = 'id asc'

    qc_id = fields.Many2one(
        'textile.material.qc',
        string='Quality Check',
        required=True,
        ondelete='cascade',
    )
    move_id = fields.Many2one(
        'stock.move',
        string='Receipt Move',
        required=True,
        readonly=True,
        ondelete='restrict',
    )
    purchase_line_id = fields.Many2one(
        'purchase.order.line',
        string='PO Line',
        related='move_id.purchase_line_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Material',
        required=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        'stock.lot',
        string='Lot / Batch',
        readonly=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit',
        required=True,
        readonly=True,
    )
    received_qty = fields.Float(
        string='Received Qty',
        digits='Product Unit',
        required=True,
        readonly=True,
    )
    passed_qty = fields.Float(
        string='Passed Qty',
        digits='Product Unit',
        default=0.0,
    )
    failed_qty = fields.Float(
        string='Failed Qty',
        digits='Product Unit',
        default=0.0,
    )
    shade_match = fields.Selection(
        selection=[
            ('na', 'N/A'),
            ('ok', 'Matched'),
            ('variation', 'Shade Variation'),
        ],
        string='Shade Check',
        default='na',
    )
    fail_reason = fields.Selection(
        selection=[
            ('shade', 'Shade Variation'),
            ('gsm_count', 'Wrong Count / GSM / Width'),
            ('damage', 'Damaged / Torn / Defective'),
            ('moisture', 'Excess Moisture / Contamination'),
            ('other', 'Other'),
        ],
        string='Fail Reason',
    )
    remarks = fields.Char(string='Remarks')

    @api.onchange('passed_qty')
    def _onchange_passed_qty(self):
        for line in self:
            if not line.uom_id:
                continue
            if line.passed_qty < 0:
                line.passed_qty = 0.0
            if line.uom_id.compare(line.passed_qty, line.received_qty) > 0:
                line.passed_qty = line.received_qty
            line.failed_qty = line.uom_id.round(max(0.0, line.received_qty - line.passed_qty))

    @api.onchange('failed_qty')
    def _onchange_failed_qty(self):
        for line in self:
            if not line.uom_id:
                continue
            if line.failed_qty < 0:
                line.failed_qty = 0.0
            if line.uom_id.compare(line.failed_qty, line.received_qty) > 0:
                line.failed_qty = line.received_qty
            line.passed_qty = line.uom_id.round(max(0.0, line.received_qty - line.failed_qty))

    @api.constrains('passed_qty', 'failed_qty', 'received_qty')
    def _check_quantities(self):
        for line in self:
            if not line.uom_id:
                continue
            if line.uom_id.compare(line.passed_qty, 0.0) < 0 or line.uom_id.compare(line.failed_qty, 0.0) < 0:
                raise ValidationError(_('Passed and Failed quantities cannot be negative (%s).', line.product_id.display_name))
            total = line.uom_id.round(line.passed_qty + line.failed_qty)
            if line.uom_id.compare(total, line.received_qty) != 0:
                raise ValidationError(_(
                    'For "%s", Passed Qty (%.2f) + Failed Qty (%.2f) must equal Received Qty (%.2f).',
                    line.product_id.display_name,
                    line.passed_qty,
                    line.failed_qty,
                    line.received_qty,
                ))

