# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    material_qc_ids = fields.One2many(
        'textile.material.qc',
        'picking_id',
        string='Quality Check Centre Batches',
    )
    material_qc_count = fields.Integer(
        string='QC Batch Count',
        compute='_compute_material_qc_count',
    )
    is_qc_receipt = fields.Boolean(
        string='Is QC Receipt',
        compute='_compute_is_qc_receipt',
        store=True,
    )

    quality_check_ids = fields.One2many(
        'textile.quality.check',
        'picking_id',
        string='Quality Checks',
    )
    quality_alert_ids = fields.One2many(
        'textile.quality.alert',
        'picking_id',
        string='Quality Alerts',
    )
    quality_check_count = fields.Integer(string='Quality Check Count', compute='_compute_quality_stats')
    quality_check_todo = fields.Integer(string='Pending Quality Checks', compute='_compute_quality_stats')
    quality_check_fail = fields.Integer(string='Failed Quality Checks', compute='_compute_quality_stats')
    quality_check_pass = fields.Integer(string='Passed Quality Checks', compute='_compute_quality_stats')
    quality_alert_count = fields.Integer(string='Quality Alert Count', compute='_compute_quality_stats')

    @api.depends('material_qc_ids')
    def _compute_material_qc_count(self):
        for picking in self:
            picking.material_qc_count = len(picking.material_qc_ids)

    @api.depends('quality_check_ids.quality_state', 'quality_alert_ids')
    def _compute_quality_stats(self):
        stats = self.env['textile.quality.check']._compute_origin_stats(self, 'picking_id')
        for picking in self:
            row = stats.get(picking.id, {})
            picking.quality_check_count = row.get('total', 0)
            picking.quality_check_todo = row.get('todo', 0)
            picking.quality_check_fail = row.get('fail', 0)
            picking.quality_check_pass = row.get('pass', 0)
            picking.quality_alert_count = row.get('alerts', 0)

    @api.depends(
        'picking_type_id.code',
        'picking_type_id.warehouse_id.material_qc_location_id',
        'location_dest_id',
        'move_ids.purchase_line_id.order_id.is_material_po',
    )
    def _compute_is_qc_receipt(self):
        for picking in self:
            qc_loc = picking.picking_type_id.warehouse_id.material_qc_location_id
            picking.is_qc_receipt = bool(
                picking.picking_type_code == 'incoming'
                and qc_loc
                and picking.location_dest_id == qc_loc
                and (not picking.purchase_id or picking.purchase_id.is_material_po)
            )

    def _create_quality_checks(self):
        Point = self.env['textile.quality.point']
        for picking in self:
            if picking.state in ('done', 'cancel'):
                continue
            Point._generate_checks_for_moves(
                {'picking_id': picking.id},
                picking.move_ids,
                picking.picking_type_id,
                picking.company_id,
                existing_checks=picking.quality_check_ids,
            )

    def action_confirm(self):
        res = super().action_confirm()
        if not self.env.context.get('skip_quality_checks'):
            self._create_quality_checks()
        return res

    def button_validate(self):
        if not self.env.context.get('skip_quality_checks'):
            # Skip QC check creation/blocking when receiving directly into Quality Check Centre
            # (those pickings are inspected inside the QC Centre after receipt validation).
            standard_pickings = self.filtered(lambda p: not p.is_qc_receipt)
            if standard_pickings:
                standard_pickings._create_quality_checks()
                self.env['textile.quality.check']._assert_no_pending_blocking_checks(
                    standard_pickings,
                    'picking_id',
                )
        return super().button_validate()

    def _action_done(self):
        res = super()._action_done()
        MaterialQC = self.env['textile.material.qc'].sudo()
        for picking in self:
            if (
                picking.state == 'done'
                and picking.is_qc_receipt
                and not picking.material_qc_ids
                and picking.move_ids.filtered(lambda m: m.state == 'done' and not m.uom_id.is_zero(m.quantity))
            ):
                qc = MaterialQC._create_from_picking(picking)
                if qc:
                    unlinked_checks = picking.quality_check_ids.filtered(lambda c: not c.material_qc_id)
                    if unlinked_checks:
                        unlinked_checks.sudo().write({'material_qc_id': qc.id})
                    picking.message_post(
                        body=_(
                            'Quality Check %s created for items received in Quality Check Centre.',
                            qc._get_html_link(),
                        )
                    )
                    if picking.purchase_id:
                        picking.purchase_id.sudo().message_post(
                            body=_(
                                'Quality Check %s created for receipt %s.',
                                qc._get_html_link(),
                                picking._get_html_link(),
                            )
                        )
        return res

    def action_view_material_qc(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_material_qc_action')
        qcs = self.material_qc_ids
        if len(qcs) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_material_qc_view_form').id, 'form')]
            action['res_id'] = qcs.id
        else:
            action['domain'] = [('id', 'in', qcs.ids)]
        return action

    def action_open_quality_check(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('picking_id', '=', self.id)],
            {'default_picking_id': self.id, 'default_company_id': self.company_id.id},
            only_pending=True,
        )

    def action_view_quality_checks(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('picking_id', '=', self.id)],
            {'default_picking_id': self.id, 'default_company_id': self.company_id.id},
            only_pending=False,
        )

    def action_view_quality_alerts(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_quality_alert_action')
        action['domain'] = [('picking_id', '=', self.id)]
        action['context'] = {'default_picking_id': self.id}
        if len(self.quality_alert_ids) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_quality_alert_view_form').id, 'form')]
            action['res_id'] = self.quality_alert_ids.id
        return action

    def action_create_quality_alert(self):
        self.ensure_one()
        product = self.move_ids[:1].product_id
        lot = self.move_line_ids[:1].lot_id
        return self.env['textile.quality.check']._action_create_origin_alert({
            'title': _('Quality Alert on %s', self.name),
            'company_id': self.company_id.id,
            'picking_id': self.id,
            'purchase_id': self.purchase_id.id,
            'partner_id': self.partner_id.id,
            'product_id': product.id if product else False,
            'lot_id': lot.id if lot else False,
        })
