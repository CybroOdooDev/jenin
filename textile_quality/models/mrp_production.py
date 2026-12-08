# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    quality_check_ids = fields.One2many(
        'textile.quality.check',
        'production_id',
        string='Quality Checks',
    )
    quality_alert_ids = fields.One2many(
        'textile.quality.alert',
        'production_id',
        string='Quality Alerts',
    )
    quality_check_count = fields.Integer(string='Quality Check Count', compute='_compute_quality_stats')
    quality_check_todo = fields.Integer(string='Pending Quality Checks', compute='_compute_quality_stats')
    quality_check_fail = fields.Integer(string='Failed Quality Checks', compute='_compute_quality_stats')
    quality_check_pass = fields.Integer(string='Passed Quality Checks', compute='_compute_quality_stats')
    quality_alert_count = fields.Integer(string='Quality Alert Count', compute='_compute_quality_stats')

    @api.depends('quality_check_ids.quality_state', 'quality_alert_ids')
    def _compute_quality_stats(self):
        stats = self.env['textile.quality.check']._compute_origin_stats(self, 'production_id')
        for mo in self:
            row = stats.get(mo.id, {})
            mo.quality_check_count = row.get('total', 0)
            mo.quality_check_todo = row.get('todo', 0)
            mo.quality_check_fail = row.get('fail', 0)
            mo.quality_check_pass = row.get('pass', 0)
            mo.quality_alert_count = row.get('alerts', 0)

    def _create_quality_checks(self):
        Point = self.env['textile.quality.point']
        for mo in self:
            if mo.state in ('done', 'cancel'):
                continue
            moves = mo.move_finished_ids.filtered(lambda m: m.product_id == mo.product_id) or mo.move_finished_ids
            Point._generate_checks_for_moves(
                {'production_id': mo.id},
                moves,
                mo.picking_type_id,
                mo.company_id,
                existing_checks=mo.quality_check_ids,
            )

    def action_confirm(self):
        res = super().action_confirm()
        if not self.env.context.get('skip_quality_checks'):
            self._create_quality_checks()
        return res

    def pre_button_mark_done(self):
        res = super().pre_button_mark_done()
        if not self.env.context.get('skip_quality_checks'):
            self._create_quality_checks()
            self.env['textile.quality.check']._assert_no_pending_blocking_checks(
                self,
                'production_id',
            )
        return res

    def action_open_quality_check(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('production_id', '=', self.id)],
            {
                'default_production_id': self.id,
                'default_product_id': self.product_id.id,
                'default_company_id': self.company_id.id,
            },
            only_pending=True,
        )

    def action_view_quality_checks(self):
        self.ensure_one()
        return self.env['textile.quality.check']._action_open_origin_checks(
            self.quality_check_ids,
            [('production_id', '=', self.id)],
            {
                'default_production_id': self.id,
                'default_product_id': self.product_id.id,
                'default_company_id': self.company_id.id,
            },
            only_pending=False,
        )

    def action_view_quality_alerts(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_quality_alert_action')
        action['domain'] = [('production_id', '=', self.id)]
        action['context'] = {'default_production_id': self.id}
        if len(self.quality_alert_ids) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_quality_alert_view_form').id, 'form')]
            action['res_id'] = self.quality_alert_ids.id
        return action

    def action_create_quality_alert(self):
        self.ensure_one()
        workcenter = getattr(self, 'knitting_machine_id', False) or self.workorder_ids[:1].workcenter_id
        lot = self.lot_producing_ids[:1]
        return self.env['textile.quality.check']._action_create_origin_alert({
            'title': _('Quality Alert on %s', self.name),
            'company_id': self.company_id.id,
            'production_id': self.id,
            'product_id': self.product_id.id,
            'lot_id': lot.id if lot else False,
            'workcenter_id': workcenter.id if workcenter else False,
        })

