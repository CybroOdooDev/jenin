# -*- coding: utf-8 -*-
from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError


class TextileQualityCheck(models.Model):
    _name = 'textile.quality.check'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Quality Check'
    _order = 'point_id, id'
    _check_company_auto = True

    @api.model
    def _default_team_id(self):
        return self.env['textile.quality.team'].search(
            ['|', ('company_id', '=', self.env.company.id), ('company_id', '=', False)],
            order='sequence, id',
            limit=1,
        )

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    point_id = fields.Many2one(
        'textile.quality.point',
        string='Control Point',
        ondelete='set null',
        check_company=True,
        index=True,
    )
    title = fields.Char(
        string='Title',
        compute='_compute_title',
        store=True,
        readonly=False,
        tracking=True,
    )
    quality_state = fields.Selection(
        selection=[
            ('none', 'To Do'),
            ('pass', 'Passed'),
            ('fail', 'Failed'),
        ],
        string='Status',
        default='none',
        required=True,
        copy=False,
        tracking=True,
        index=True,
    )
    control_date = fields.Datetime(string='Control Date', readonly=True, copy=False, tracking=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    team_id = fields.Many2one(
        'textile.quality.team',
        string='Team',
        required=True,
        compute='_compute_team_id',
        store=True,
        readonly=False,
        default=_default_team_id,
        check_company=True,
        tracking=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Responsible',
        tracking=True,
        check_company=True,
    )

    product_id = fields.Many2one(
        'product.product',
        string='Product',
        domain="[('type', '=', 'consu')]",
        check_company=True,
        index=True,
    )
    picking_id = fields.Many2one(
        'stock.picking',
        string='Picking',
        ondelete='cascade',
        check_company=True,
        index=True,
    )
    production_id = fields.Many2one(
        'mrp.production',
        string='Production Order',
        ondelete='cascade',
        check_company=True,
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        related='picking_id.partner_id',
        readonly=True,
    )
    lot_ids = fields.Many2many(
        'stock.lot',
        'textile_quality_check_lot_rel',
        'check_id',
        'lot_id',
        string='Lot/Serial',
        domain="[('product_id', '=', product_id)]",
        check_company=True,
    )
    move_line_id = fields.Many2one(
        'stock.move.line',
        string='Stock Move Line',
        ondelete='set null',
        check_company=True,
        index=True,
    )
    lot_name = fields.Char(
        string='Lot/Serial Number Name',
        related='move_line_id.lot_name',
    )
    lot_line_id = fields.Many2one(
        'stock.lot',
        string='Lot/Serial Line',
        compute='_compute_lot_line_id',
        store=True,
    )

    measure_on = fields.Selection(
        selection=[
            ('operation', 'Operation'),
            ('product', 'Product'),
            ('move_line', 'Quantity'),
        ],
        string='Control per',
        default='product',
        required=True,
        compute='_compute_measure_on',
        store=True,
        readonly=False,
    )
    test_type = fields.Selection(
        selection=[
            ('passfail', 'Pass - Fail'),
            ('measure', 'Measure'),
            ('instructions', 'Instructions'),
            ('picture', 'Take a Picture'),
        ],
        string='Test Type',
        default='passfail',
        required=True,
        compute='_compute_test_type',
        store=True,
        readonly=False,
        tracking=True,
    )

    measure = fields.Float(string='Measure', default=0.0, digits='Product Unit', tracking=True)
    quality_rate = fields.Float(
        string='Quality Rate',
        compute='_compute_quality_rate',
        store=True,
        aggregator='avg',
    )
    measure_success = fields.Selection(
        selection=[
            ('none', 'No measure'),
            ('pass', 'Pass'),
            ('fail', 'Fail'),
        ],
        string='Measure Success',
        compute='_compute_measure_success',
        store=True,
        readonly=True,
    )
    norm_unit = fields.Char(related='point_id.norm_unit', readonly=True)
    tolerance_min = fields.Float(string='Min Tolerance', related='point_id.tolerance_min', readonly=True)
    tolerance_max = fields.Float(string='Max Tolerance', related='point_id.tolerance_max', readonly=True)
    warning_message = fields.Text(compute='_compute_warning_message')

    qty_line = fields.Float(string='Quantity', compute='_compute_qty_line')
    qty_to_test = fields.Float(string='Quantity to Test', compute='_compute_qty_to_test', digits='Product Unit')
    qty_tested = fields.Float(string='Quantity Tested', digits='Product Unit')
    qty_passed = fields.Float(string='Quantity Passed', compute='_compute_qty_passed_failed', store=True)
    qty_failed = fields.Float(string='Quantity Failed', compute='_compute_qty_passed_failed', store=True)
    uom_id = fields.Many2one('uom.uom', string='Unit', compute='_compute_uom_id')

    product_tracking = fields.Selection(related='product_id.tracking')
    show_lot_text = fields.Boolean(compute='_compute_show_lot_text')
    allowed_product_ids = fields.Many2many('product.product', compute='_compute_allowed_product_ids')
    hide_picking_id = fields.Boolean(compute='_compute_hide_fields')
    hide_production_id = fields.Boolean(compute='_compute_hide_fields')

    picture = fields.Binary(string='Picture', attachment=True)
    note = fields.Html(string='Note', compute='_compute_note', store=True, readonly=False)
    failure_message = fields.Html(related='point_id.failure_message', readonly=True)
    additional_note = fields.Text(string='Additional Note')
    failure_location_id = fields.Many2one('stock.location', string='Failure Location', check_company=True)

    alert_ids = fields.One2many('textile.quality.alert', 'check_id', string='Alerts')
    alert_count = fields.Integer(string='# Quality Alerts', compute='_compute_alert_count')

    @api.depends('point_id')
    def _compute_title(self):
        for check in self:
            if check.point_id:
                check.title = check.point_id.title

    @api.depends('point_id')
    def _compute_note(self):
        for check in self:
            if check.point_id:
                check.note = check.point_id.note

    @api.depends('point_id')
    def _compute_team_id(self):
        for check in self:
            if check.point_id:
                check.team_id = check.point_id.team_id.id

    @api.depends('point_id')
    def _compute_measure_on(self):
        for check in self:
            if check.point_id:
                check.measure_on = check.point_id.measure_on

    @api.depends('point_id')
    def _compute_test_type(self):
        for check in self:
            if check.point_id:
                check.test_type = check.point_id.test_type

    @api.depends('move_line_id.lot_id')
    def _compute_lot_line_id(self):
        for check in self:
            check.lot_line_id = check.move_line_id.lot_id

    @api.depends('quality_state')
    def _compute_quality_rate(self):
        for check in self:
            check.quality_rate = 100.0 if check.quality_state == 'pass' else 0.0

    @api.depends('test_type', 'measure', 'tolerance_min', 'tolerance_max', 'quality_state')
    def _compute_measure_success(self):
        for check in self:
            if check.test_type != 'measure':
                check.measure_success = 'none'
                continue
            if check.quality_state == 'none' and not check.measure:
                check.measure_success = 'none'
            elif check.tolerance_min <= check.measure <= check.tolerance_max:
                check.measure_success = 'pass'
            else:
                check.measure_success = 'fail'

    @api.depends('test_type', 'measure_success', 'failure_message')
    def _compute_warning_message(self):
        for check in self:
            if check.test_type == 'measure' and check.measure_success == 'fail':
                check.warning_message = _('Measured value is outside tolerance.')
            else:
                check.warning_message = False

    def _compute_qty_line(self):
        for check in self:
            if check.move_line_id:
                check.qty_line = check.move_line_id.quantity
            else:
                check.qty_line = check.qty_tested

    def _compute_qty_to_test(self):
        for check in self:
            check.qty_to_test = check.qty_line

    @api.depends('quality_state', 'qty_tested')
    def _compute_qty_passed_failed(self):
        for check in self:
            if check.quality_state == 'pass':
                check.qty_passed = check.qty_tested
                check.qty_failed = 0.0
            elif check.quality_state == 'fail':
                check.qty_passed = 0.0
                check.qty_failed = check.qty_tested
            else:
                check.qty_passed = 0.0
                check.qty_failed = 0.0

    def _compute_uom_id(self):
        for check in self:
            check.uom_id = check.move_line_id.product_uom_id or check.product_id.uom_id

    @api.depends('lot_ids', 'lot_name')
    def _compute_show_lot_text(self):
        for check in self:
            check.show_lot_text = bool(not check.lot_ids and check.lot_name)

    @api.depends('picking_id', 'production_id')
    def _compute_allowed_product_ids(self):
        for check in self:
            if check.picking_id:
                check.allowed_product_ids = check.picking_id.move_ids.product_id
            elif check.production_id:
                check.allowed_product_ids = check.production_id.move_finished_ids.product_id
            else:
                check.allowed_product_ids = False

    @api.depends('picking_id', 'production_id')
    def _compute_hide_fields(self):
        for check in self:
            check.hide_picking_id = bool(check.production_id and not check.picking_id)
            check.hide_production_id = bool(check.picking_id and not check.production_id)

    def _compute_alert_count(self):
        Alert = self.env['textile.quality.alert']
        counts = {
            check.id: count
            for check, count in Alert._read_group(
                [('check_id', 'in', self.ids)],
                ['check_id'],
                ['__count'],
            )
        }
        for check in self:
            check.alert_count = counts.get(check.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = Sequence.next_by_code('textile.quality.check') or _('New')
        return super().create(vals_list)

    def _set_result_state(self, state):
        now = fields.Datetime.now()
        for check in self:
            check.write({
                'quality_state': state,
                'user_id': check.user_id.id or self.env.user.id,
                'control_date': now,
            })

    def do_pass(self):
        self._set_result_state('pass')
        for check in self:
            check.message_post(body=_('Quality Check marked as Passed by %s.', self.env.user.display_name))
        return True

    def do_fail(self):
        self._set_result_state('fail')
        for check in self:
            check.message_post(body=_('Quality Check marked as Failed by %s.', self.env.user.display_name))
        return True

    def do_measure(self):
        """Automatically pass or fail based on configured numeric tolerance."""
        for check in self:
            if check.test_type != 'measure':
                raise UserError(_('Auto-evaluation applies only to Measure checks.'))
            if check.tolerance_min <= check.measure <= check.tolerance_max:
                check.do_pass()
            else:
                check.do_fail()
        return True

    def do_reset_to_todo(self):
        self.write({'quality_state': 'none', 'control_date': False})
        return True

    def action_create_alert(self):
        self.ensure_one()
        default_stage = self.env['textile.quality.alert.stage'].search([], order='sequence, id', limit=1)
        lot = self.lot_line_id or self.lot_ids[:1]
        alert = self.env['textile.quality.alert'].create({
            'title': _('%s: %s', self.name, self.title or (self.product_id.display_name if self.product_id else _('Quality Issue'))),
            'stage_id': default_stage.id,
            'team_id': self.team_id.id,
            'company_id': self.company_id.id,
            'product_id': self.product_id.id,
            'lot_id': lot.id if lot else False,
            'partner_id': self.partner_id.id,
            'picking_id': self.picking_id.id,
            'production_id': self.production_id.id,
            'check_id': self.id,
            'description': self.additional_note or '',
        })
        return {
            'name': _('Quality Alert'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.quality.alert',
            'view_mode': 'form',
            'res_id': alert.id,
        }

    def action_view_alerts(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_quality.textile_quality_alert_action')
        action['domain'] = [('check_id', '=', self.id)]
        action['context'] = {'default_check_id': self.id}
        if len(self.alert_ids) == 1:
            action['views'] = [(self.env.ref('textile_quality.textile_quality_alert_view_form').id, 'form')]
            action['res_id'] = self.alert_ids.id
        return action

    @api.model
    def _compute_origin_stats(self, records, fk_field):
        """Aggregate check counts (total, todo, fail, pass) and alert counts by parent FK."""
        stats = {rec.id: {'total': 0, 'todo': 0, 'fail': 0, 'pass': 0, 'alerts': 0} for rec in records}
        if not records:
            return stats
        for parent, q_state, count in self._read_group(
            [(fk_field, 'in', records.ids)],
            [fk_field, 'quality_state'],
            ['__count'],
        ):
            if parent and parent.id in stats:
                stats[parent.id]['total'] += count
                if q_state == 'none':
                    stats[parent.id]['todo'] += count
                elif q_state == 'fail':
                    stats[parent.id]['fail'] += count
                elif q_state == 'pass':
                    stats[parent.id]['pass'] += count
        Alert = self.env['textile.quality.alert']
        for parent, count in Alert._read_group(
            [(fk_field, 'in', records.ids)],
            [fk_field],
            ['__count'],
        ):
            if parent and parent.id in stats:
                stats[parent.id]['alerts'] += count
        return stats

    @api.model
    def _assert_no_pending_blocking_checks(self, records, fk_field):
        for rec in records:
            pending = self.sudo().search([
                (fk_field, '=', rec.id),
                ('quality_state', '=', 'none'),
            ])
            if pending:
                raise UserError(_(
                    'Please complete pending quality checks for %s before proceeding: %s',
                    rec.display_name,
                    ', '.join(pending.mapped('name')),
                ))

    @api.model
    def _action_open_origin_checks(self, checks, domain, default_ctx=None, only_pending=False):
        target = checks.filtered(lambda c: c.quality_state == 'none') if only_pending else checks
        action = self.env['ir.actions.actions']._for_xml_id(
            'textile_quality.textile_quality_check_action'
        )
        action['domain'] = domain
        action['context'] = dict(default_ctx or {})
        form_view_id = self.env.ref('textile_quality.textile_quality_check_view_form').id
        if only_pending and target:
            action['views'] = [(form_view_id, 'form')]
            action['res_id'] = target[0].id
        elif len(checks) == 1:
            action['views'] = [(form_view_id, 'form')]
            action['res_id'] = checks.id
        return action

    @api.model
    def _action_create_origin_alert(self, alert_vals):
        default_stage = self.env['textile.quality.alert.stage'].search([], order='sequence, id', limit=1)
        default_team = self.env['textile.quality.team'].search(
            ['|', ('company_id', '=', self.env.company.id), ('company_id', '=', False)],
            order='sequence, id',
            limit=1,
        )
        vals = dict(alert_vals)
        vals.setdefault('stage_id', default_stage.id)
        vals.setdefault('team_id', default_team.id)
        alert = self.env['textile.quality.alert'].create(vals)
        return {
            'name': _('Quality Alert'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.quality.alert',
            'view_mode': 'form',
            'res_id': alert.id,
        }
