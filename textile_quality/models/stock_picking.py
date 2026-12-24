# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import Command, api, fields, models


class StockPicking(models.Model):
    """Extend stock pickings with quality check gates and alerts."""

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
    quality_random_point_ids = fields.Many2many(
        'textile.quality.point',
        'textile_quality_point_picking_random_rel',
        'picking_id',
        'point_id',
        string='Random Control Points Decided',
        copy=False,
        help='Random Control Points already decided for this transfer, so each '
             'one is rolled once and not again on every check generation.',
    )
    quality_check_count = fields.Integer(compute='_compute_quality_stats')
    quality_check_todo = fields.Integer(string='Pending Quality Checks', compute='_compute_quality_stats')
    quality_check_fail = fields.Integer(string='Failed Quality Checks', compute='_compute_quality_stats')
    quality_check_pass = fields.Integer(string='Passed Quality Checks', compute='_compute_quality_stats')
    quality_alert_count = fields.Integer(compute='_compute_quality_stats')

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
                owner=picking,
            )

    def action_confirm(self):
        """Generate quality checks when confirming stock transfers."""
        res = super().action_confirm()
        if not self.env.context.get('skip_quality_checks'):
            self._create_quality_checks()
        return res

    def button_validate(self):
        """Block transfer validation until pending quality checks finish."""
        if not self.env.context.get('skip_quality_checks'):
            self._create_quality_checks()
            self.env['textile.quality.check']._assert_no_pending_blocking_checks(
                self,
                'picking_id',
                blocking=lambda picking, pending: picking._quality_blocking_checks(pending),
            )
        res = super().button_validate()
        for check in self.mapped('quality_check_ids').filtered(lambda c: not c.lot_ids and c.move_line_id.lot_id):
            check.sudo().write({'lot_ids': [Command.set([check.move_line_id.lot_id.id])]})
        return res

    def _quality_moves_in_progress(self):
        """Return moves with a quantity, preferring picked ones."""
        self.ensure_one()
        moves = self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.quantity)
        picked = moves.filtered('picked')
        return picked or moves

    def _quality_blocking_checks(self, pending):
        """Return pending checks that must complete before validation."""
        self.ensure_one()
        products = self._quality_moves_in_progress().product_id
        if not products:
            return pending
        return pending.filtered(
            lambda c: not c.product_id or c.measure_on == 'operation' or c.product_id in products,
        )

    def _action_done(self):
        res = super()._action_done()
        for picking in self.filtered(lambda p: p.state == 'done'):
            done_products = picking.move_ids.filtered(lambda m: m.state == 'done').product_id
            leftover = picking.quality_check_ids.filtered(
                lambda c, dp=done_products: (
                    c.quality_state == 'none'
                    and c.product_id
                    and c.measure_on != 'operation'
                    and c.product_id not in dp
                ),
            )
            for backorder in picking.backorder_ids.filtered(lambda b: b.state not in ('done', 'cancel')):
                backorder.sudo().quality_random_point_ids |= picking.quality_random_point_ids
                moved = leftover.filtered(lambda c, b=backorder: c.product_id in b.move_ids.product_id)
                moved.sudo().write({'picking_id': backorder.id})
                leftover -= moved
            leftover.sudo().unlink()
        return res

    def action_open_quality_check(self):
        """Open pending quality checks linked to this transfer."""
        self.ensure_one()
        self._create_quality_checks()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('picking_id', '=', self.id)],
            {'default_picking_id': self.id, 'default_company_id': self.company_id.id},
            only_pending=True,
        )

    def action_view_quality_checks(self):
        """Open all quality checks linked to this transfer."""
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('picking_id', '=', self.id)],
            {'default_picking_id': self.id, 'default_company_id': self.company_id.id},
            only_pending=False,
        )

    def action_view_quality_alerts(self):
        """Open quality alerts linked to this transfer."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_quality_alert_action')
        action['domain'] = [('picking_id', '=', self.id)]
        action['context'] = {'default_picking_id': self.id}
        if len(self.quality_alert_ids) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_quality_alert_view_form').id, 'form')]
            action['res_id'] = self.quality_alert_ids.id
        return action

    def action_create_quality_alert(self):
        """Create a quality alert prefilled from this transfer."""
        self.ensure_one()
        product = self.move_ids[:1].product_id
        lot = self.move_line_ids[:1].lot_id
        return self.env['textile.quality.check']._action_create_origin_alert({
            'title': self.env._('Quality Alert on %(picking)s', picking=self.name),
            'company_id': self.company_id.id,
            'picking_id': self.id,
            'purchase_id': self.purchase_id.id,
            'partner_id': self.partner_id.id,
            'product_id': product.id if product else False,
            'lot_id': lot.id if lot else False,
        })
