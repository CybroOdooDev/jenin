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
        compute='_compute_purchase_id',
        store=True,
        readonly=True,
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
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
        help='Destination inventory location where QC-passed items will be stored.',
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
        string='Return Transfer',
        readonly=True,
        copy=False,
    )
    return_picking_state = fields.Selection(
        related='return_picking_id.state',
        string='Return Status',
        readonly=True,
    )
    quality_check_ids = fields.One2many(
        'textile.quality.check',
        'material_qc_id',
        string='Quality Checks',
    )
    quality_alert_ids = fields.One2many(
        'textile.quality.alert',
        'material_qc_id',
        string='Quality Alerts',
    )
    quality_check_count = fields.Integer(string='Quality Check Count', compute='_compute_quality_stats')
    quality_check_todo = fields.Integer(string='Pending Quality Checks', compute='_compute_quality_stats')
    quality_alert_count = fields.Integer(string='Quality Alert Count', compute='_compute_quality_stats')
    notes = fields.Text(string='Inspection Notes')

    @api.depends('quality_check_ids.quality_state', 'quality_alert_ids')
    def _compute_quality_stats(self):
        stats = self.env['textile.quality.check']._compute_origin_stats(self, 'material_qc_id')
        for qc in self:
            row = stats.get(qc.id, {})
            qc.quality_check_count = row.get('total', 0)
            qc.quality_check_todo = row.get('todo', 0)
            qc.quality_alert_count = row.get('alerts', 0)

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

    @api.depends('picking_id', 'picking_id.move_ids.purchase_line_id.order_id')
    def _compute_purchase_id(self):
        for qc in self:
            qc.purchase_id = qc.picking_id.move_ids.purchase_line_id.order_id[:1]

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = Sequence.next_by_code('textile.material.qc') or _('New')
        return super().create(vals_list)

    @api.model
    def _create_from_picking(self, picking):
        """Build a pending QC inspection record from a validated incoming receipt."""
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

    def _prepare_pass_move_vals(self, orig_move, picking, total_qty):
        return {
            'product_id': orig_move.product_id.id,
            'product_uom_qty': total_qty,
            'uom_id': orig_move.uom_id.id,
            'picking_id': picking.id,
            'picking_type_id': picking.picking_type_id.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'company_id': picking.company_id.id,
            'partner_id': False,
            'procure_method': 'make_to_stock',
            'move_orig_ids': [Command.link(orig_move.id)],
            'origin': picking.origin,
            'reference_ids': [Command.set(orig_move.reference_ids.ids)],
        }

    def _prepare_return_picking_vals(self, return_type):
        self.ensure_one()
        return {
            'picking_type_id': return_type.id,
            'location_id': self.qc_location_id.id,
            'location_dest_id': self.picking_id.location_id.id,
            'partner_id': self.partner_id.id,
            'transporter_id': self.picking_id.transporter_id.id,
            'return_id': self.picking_id.id,
            'origin': _("QC Return: %s (%s)", self.name, self.picking_id.name),
            'company_id': self.company_id.id,
        }

    def _prepare_return_move_vals(self, orig_move, picking, total_qty):
        return {
            'product_id': orig_move.product_id.id,
            'product_uom_qty': total_qty,
            'uom_id': orig_move.uom_id.id,
            'picking_id': picking.id,
            'picking_type_id': picking.picking_type_id.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'company_id': picking.company_id.id,
            'partner_id': picking.partner_id.id,
            'procure_method': 'make_to_stock',
            'move_orig_ids': [Command.link(orig_move.id)],
            'origin_returned_move_id': orig_move.id,
            'purchase_line_id': orig_move.purchase_line_id.id,
            'to_refund': True,
            'origin': picking.origin,
            'reference_ids': [Command.set(orig_move.reference_ids.ids)],
        }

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

            if is_return:
                move_vals = self._prepare_return_move_vals(orig_move, picking, total_qty)
            else:
                move_vals = self._prepare_pass_move_vals(orig_move, picking, total_qty)

            move = Move.create(move_vals)
            move_qc_pairs.append((move, qc_lines))

        if not picking.move_ids:
            picking.unlink()
            return Picking

        picking.with_context(skip_quality_checks=True).action_confirm()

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

    def _post_qc_validate_hook(self, summary_parts):
        """Post validation summary to QC and linked Purchase Order chatter."""
        self.ensure_one()
        if summary_parts:
            body = '<br/>'.join(summary_parts)
            self.message_post(body=body)
            if self.purchase_id:
                self.purchase_id.sudo().message_post(
                    body=_('Quality Check %s validated:<br/>%s', self._get_html_link(), body)
                )

    def action_validate_qc(self):
        """Validate QC: move passed qty to inventory and prepare return for failed qty."""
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
                self.env['textile.quality.check']._assert_no_pending_blocking_checks(
                    qc,
                    'material_qc_id',
                )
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
                    pass_picking.with_context(skip_backorder=True, skip_quality_checks=True).button_validate()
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
                    qc._prepare_return_picking_vals(return_type),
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
                summary_parts.append(_('Failed items queued for Return via %s', qc.return_picking_id._get_html_link()))
            qc._post_qc_validate_hook(summary_parts)
        return True

    def action_complete_return(self):
        """Validate the generated Return picking from the QC form."""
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
            res = ret.with_context(skip_backorder=True, skip_sms=True, skip_quality_checks=True).button_validate()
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
            'name': _('Return Transfer'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.return_picking_id.id,
        }

    def action_open_quality_check(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('material_qc_id', '=', self.id)],
            {
                'default_material_qc_id': self.id,
                'default_picking_id': self.picking_id.id,
                'default_company_id': self.company_id.id,
            },
            only_pending=True,
        )

    def action_view_quality_checks(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('material_qc_id', '=', self.id)],
            {
                'default_material_qc_id': self.id,
                'default_picking_id': self.picking_id.id,
                'default_company_id': self.company_id.id,
            },
            only_pending=False,
        )

    def action_view_quality_alerts(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_quality_alert_action')
        action['domain'] = [('material_qc_id', '=', self.id)]
        action['context'] = {'default_material_qc_id': self.id}
        if len(self.quality_alert_ids) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_quality_alert_view_form').id, 'form')]
            action['res_id'] = self.quality_alert_ids.id
        return action

    def action_create_quality_alert(self):
        self.ensure_one()
        failed_line = self.line_ids.filtered(lambda l: l.failed_qty > 0.0)[:1] or self.line_ids[:1]
        return self.env['textile.quality.check']._action_create_origin_alert({
            'title': _('Quality Alert for %s (%s)', self.name, self.picking_id.name),
            'company_id': self.company_id.id,
            'material_qc_id': self.id,
            'picking_id': self.picking_id.id,
            'purchase_id': self.purchase_id.id,
            'partner_id': self.partner_id.id,
            'product_id': failed_line.product_id.id if failed_line else False,
            'lot_id': failed_line.lot_id.id if failed_line else False,
        })

    @api.model
    def _load_demo_data(self):
        """Idempotently load or repair demo Material POs and Quality Checks."""
        self.env['stock.warehouse'].search([])._ensure_material_qc_setup()

        PurchaseOrder = self.env['purchase.order']
        StockQuant = self.env['stock.quant']
        today = fields.Datetime.today()
        yarn = self.env.ref('textile_purchase.demo_material_yarn').product_variant_id
        greige = self.env.ref('textile_purchase.demo_material_greige').product_variant_id
        dye = self.env.ref('textile_purchase.demo_material_dye').product_variant_id
        kg_uom = self.env.ref('uom.product_uom_kgm')
        admin = self.env.ref('base.user_admin')

        def _has_available_stock(items, location):
            return all(
                StockQuant._get_available_quantity(
                    item.product_id,
                    location,
                    lot_id=item.lot_id if 'lot_id' in item._fields else False,
                    strict=True,
                ) >= qty
                for item, qty in items
                if item.product_id.is_storable
            )

        def _ensure_received_qc_po(xml_id, po_vals, lr_no, vehicle_no):
            po, created = PurchaseOrder._ensure_demo_material_po(xml_id, po_vals, confirm=True)
            open_pickings = po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            if open_pickings:
                open_pickings.write({'lr_no': lr_no, 'vehicle_no': vehicle_no})
                open_pickings.button_validate()
            for picking in po.picking_ids.filtered(
                lambda p: p.state == 'done' and p.is_qc_receipt and not p.material_qc_ids
            ):
                done_moves = [(m, m.quantity) for m in picking.move_ids.filtered(lambda m: m.state == 'done')]
                if not created and not _has_available_stock(done_moves, picking.location_dest_id):
                    continue
                self._create_from_picking(picking)
            return po, created

        _ensure_received_qc_po(
            'textile_quality.demo_po_pending_qc',
            {
                'partner_id': self.env.ref('textile_purchase.demo_partner_supplier_kaveri').id,
                'is_material_po': True,
                'broker_id': self.env.ref('textile_purchase.demo_partner_broker_laxmi').id,
                'transporter_id': self.env.ref('textile_purchase.demo_partner_transporter_bluestar').id,
                'user_id': admin.id,
                'order_line': [
                    Command.create({
                        'product_id': yarn.id,
                        'product_qty': 120.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 240.0,
                        'shade_lot_ref': 'RAW-ECRU-QC01',
                        'date_planned': today,
                    }),
                    Command.create({
                        'product_id': greige.id,
                        'product_qty': 80.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 310.0,
                        'shade_lot_ref': 'GRG-QC02',
                        'date_planned': today,
                    }),
                ],
            },
            'LR-TIR-8821',
            'TN-39-BT-4120',
        )

        partial_po, partial_created = _ensure_received_qc_po(
            'textile_quality.demo_po_partial_qc_done',
            {
                'partner_id': self.env.ref('textile_purchase.demo_partner_supplier_lotus').id,
                'is_material_po': True,
                'agent_id': self.env.ref('textile_purchase.demo_partner_agent_deccan').id,
                'transporter_id': self.env.ref('textile_purchase.demo_partner_transporter_bluestar').id,
                'user_id': admin.id,
                'order_line': [
                    Command.create({
                        'product_id': yarn.id,
                        'product_qty': 200.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 245.0,
                        'shade_lot_ref': 'YRN-LOT-77',
                        'date_planned': today,
                    }),
                    Command.create({
                        'product_id': dye.id,
                        'product_qty': 50.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 520.0,
                        'shade_lot_ref': 'RB-BATCH-12',
                        'date_planned': today,
                    }),
                ],
            },
            'LR-SRT-9045',
            'GJ-05-TK-7789',
        )

        for qc in partial_po.material_qc_ids.filtered(lambda q: q.state == 'pending'):
            qc_lines = [(line, line.received_qty) for line in qc.line_ids]
            if not partial_created and not _has_available_stock(qc_lines, qc.qc_location_id):
                continue
            yarn_line = qc.line_ids.filtered(lambda l: l.product_id == yarn)[:1]
            if yarn_line and yarn_line.received_qty >= 200.0:
                yarn_line.write({
                    'passed_qty': 160.0,
                    'failed_qty': 40.0,
                    'shade_match': 'variation',
                    'fail_reason': 'shade',
                    'remarks': 'Cones with shade variation returned to vendor',
                })
            qc.action_validate_qc()
            if qc.return_picking_id:
                qc.action_complete_return()

        self._load_enterprise_demo_records(partial_po, yarn)

    @api.model
    def _ensure_demo_record(self, model_name, xml_id, vals):
        existing = self.env.ref(xml_id, raise_if_not_found=False)
        if existing and existing._name == model_name:
            return existing, False
        record = self.env[model_name].create(vals)
        self.env['ir.model.data'].sudo()._update_xmlids([{
            'xml_id': xml_id,
            'record': record,
            'noupdate': True,
        }])
        return record, True

    @api.model
    def _load_enterprise_demo_records(self, partial_po, yarn):
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)],
            order='sequence, id',
            limit=1,
        )
        if not warehouse:
            return
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        main_team = self.env.ref('textile_quality.quality_team_main')
        poplin = self.env.ref('textile_purchase.demo_material_poplin').product_variant_id
        greige = self.env.ref('textile_purchase.demo_material_greige').product_variant_id
        shade_reason = self.env.ref('textile_quality.reason_shade_variation')
        gsm_reason = self.env.ref('textile_quality.reason_gsm_width')
        shade_tag = self.env.ref('textile_quality.quality_tag_shade_hold')
        supplier_tag = self.env.ref('textile_quality.quality_tag_supplier')

        in_types = [t.id for t in (warehouse.in_type_id, warehouse.material_qc_in_type_id) if t]
        if in_types:
            self._ensure_demo_record(
                'textile.quality.point',
                'textile_quality.demo_qcp_fabric_gsm',
                {
                    'title': 'Finished Fabric GSM Tolerance Check',
                    'team_id': lab_team.id,
                    'product_ids': [Command.set([poplin.id])],
                    'picking_type_ids': [Command.set(in_types)],
                    'measure_on': 'move_line',
                    'control_frequency': 'all',
                    'test_type': 'measure',
                    'norm': 120.0,
                    'norm_unit': 'GSM',
                    'tolerance_min': 115.0,
                    'tolerance_max': 125.0,
                    'reason_id': gsm_reason.id,
                    'is_blocking': True,
                    'note': '<p>Measure sample GSM for incoming Dyed Poplin Fabric rolls (115 - 125 GSM).</p>',
                },
            )

        if warehouse.manu_type_id:
            self._ensure_demo_record(
                'textile.quality.point',
                'textile_quality.demo_qcp_knitting_gsm',
                {
                    'title': 'In-Process Greige Knitting GSM Check',
                    'team_id': main_team.id,
                    'product_ids': [Command.set([greige.id])],
                    'picking_type_ids': [Command.set([warehouse.manu_type_id.id])],
                    'measure_on': 'operation',
                    'control_frequency': 'all',
                    'test_type': 'measure',
                    'norm': 180.0,
                    'norm_unit': 'GSM',
                    'tolerance_min': 174.0,
                    'tolerance_max': 186.0,
                    'reason_id': gsm_reason.id,
                    'is_blocking': True,
                    'note': '<p>Verify target GSM (174 - 186 GSM) before closing Greige Manufacturing Orders.</p>',
                },
            )

        partial_qc = partial_po.material_qc_ids[:1]
        failed_yarn_check, check_created = self._ensure_demo_record(
            'textile.quality.check',
            'textile_quality.demo_qc_yarn_moisture',
            {
                'title': 'Yarn Moisture Check (YRN-LOT-77)',
                'team_id': lab_team.id,
                'product_id': yarn.id,
                'qty_tested': 200.0,
                'picking_id': partial_po.picking_ids[:1].id,
                'material_qc_id': partial_qc.id,
                'test_type': 'measure',
                'norm': 8.0,
                'norm_unit': '%',
                'tolerance_min': 0.0,
                'tolerance_max': 8.5,
                'measure': 9.2,
                'reason_id': shade_reason.id,
                'tag_ids': [Command.set([shade_tag.id, supplier_tag.id])],
                'additional_note': 'Cones from YRN-LOT-77 measured 9.2% moisture (above 8.5% max) with shade variation.',
            },
        )
        if check_created:
            failed_yarn_check.do_measure()

        qcp_fabric = self.env.ref('textile_quality.demo_qcp_fabric_gsm', raise_if_not_found=False)
        passed_fabric_check, fab_created = self._ensure_demo_record(
            'textile.quality.check',
            'textile_quality.demo_qc_fabric_gsm',
            {
                'title': 'Dyed Poplin GSM Measurement',
                'point_id': qcp_fabric.id if qcp_fabric else False,
                'team_id': lab_team.id,
                'product_id': poplin.id,
                'qty_tested': 100.0,
                'test_type': 'measure',
                'norm': 120.0,
                'norm_unit': 'GSM',
                'tolerance_min': 115.0,
                'tolerance_max': 125.0,
                'measure': 121.5,
            },
        )
        if fab_created:
            passed_fabric_check.do_measure()

        analysis_stage = self.env.ref('textile_quality.quality_alert_stage_analysis')
        self._ensure_demo_record(
            'textile.quality.alert',
            'textile_quality.demo_alert_shade',
            {
                'title': 'Shade Variation & High Moisture in 40s Yarn (YRN-LOT-77)',
                'stage_id': analysis_stage.id,
                'priority': '2',
                'team_id': lab_team.id,
                'reason_id': shade_reason.id,
                'tag_ids': [Command.set([shade_tag.id, supplier_tag.id])],
                'product_id': yarn.id,
                'partner_id': partial_po.partner_id.id,
                'purchase_id': partial_po.id,
                'picking_id': partial_po.picking_ids[:1].id,
                'check_id': failed_yarn_check.id,
                'material_qc_id': partial_qc.id,
                'description': 'Measured 9.2% moisture and visible shade variation on 40 kg cones.',
                'action_corrective': 'Segregated 40 kg non-conforming cones and returned to Lotus Dyeing & Fabrics.',
                'action_preventive': 'Require vendor pre-dispatch shade band and moisture certificate before shipment.',
            },
        )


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
        string='Product',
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

