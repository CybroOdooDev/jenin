# -*- coding: utf-8 -*-
from odoo import _, api, Command, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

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
            self._create_quality_checks()
            self.env['textile.quality.check']._assert_no_pending_blocking_checks(
                self,
                'picking_id',
            )
        res = super().button_validate()
        for check in self.mapped('quality_check_ids').filtered(lambda c: not c.lot_ids and c.move_line_id.lot_id):
            check.sudo().write({'lot_ids': [Command.set([check.move_line_id.lot_id.id])]})
        return res

    def action_open_quality_check(self):
        self.ensure_one()
        self._create_quality_checks()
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
