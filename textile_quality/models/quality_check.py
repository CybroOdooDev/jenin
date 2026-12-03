# -*- coding: utf-8 -*-
from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError


class TextileQualityCheck(models.Model):
    _name = 'textile.quality.check'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Quality Check'
    _order = 'id desc'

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
    title = fields.Char(string='Title', tracking=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    team_id = fields.Many2one(
        'textile.quality.team',
        string='Quality Team',
        required=True,
        default=_default_team_id,
        tracking=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Inspector',
        tracking=True,
        check_company=True,
    )
    control_date = fields.Datetime(string='Control Date', readonly=True, copy=False)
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

    # Triggers & Source Links
    point_id = fields.Many2one(
        'textile.quality.point',
        string='Control Point',
        ondelete='set null',
        check_company=True,
        index=True,
    )
    test_type = fields.Selection(
        selection=[
            ('passfail', 'Pass - Fail'),
            ('measure', 'Measure'),
            ('instructions', 'Instructions'),
            ('picture', 'Take a Picture'),
        ],
        string='Type',
        default='passfail',
        required=True,
        tracking=True,
    )
    is_blocking = fields.Boolean(
        string='Blocking Check',
        default=True,
        help='If enabled, pending checks block standard transfers or production completion.',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        check_company=True,
        index=True,
    )
    product_tmpl_id = fields.Many2one(
        'product.template',
        related='product_id.product_tmpl_id',
        store=True,
        readonly=True,
    )
    material_type = fields.Selection(
        related='product_id.product_tmpl_id.material_type',
        store=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        'stock.lot',
        string='Lot / Serial',
        check_company=True,
    )
    qty_tested = fields.Float(string='Quantity Checked', digits='Product Unit')
    picking_id = fields.Many2one(
        'stock.picking',
        string='Transfer',
        ondelete='cascade',
        check_company=True,
        index=True,
    )
    move_id = fields.Many2one(
        'stock.move',
        string='Stock Move',
        ondelete='set null',
    )
    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        ondelete='cascade',
        check_company=True,
        index=True,
    )
    material_qc_id = fields.Many2one(
        'textile.material.qc',
        string='QC Centre Batch',
        ondelete='set null',
        check_company=True,
        index=True,
    )
    purchase_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        compute='_compute_source_links',
        store=True,
        readonly=True,
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        compute='_compute_source_links',
        store=True,
        readonly=True,
    )
    picking_type_id = fields.Many2one(
        'stock.picking.type',
        string='Operation Type',
        compute='_compute_source_links',
        store=True,
        readonly=True,
    )

    # Enterprise Measure / Picture / Instructions
    measure = fields.Float(string='Measure', digits='Product Unit')
    norm = fields.Float(string='Target Norm', digits='Product Unit')
    norm_unit = fields.Char(string='Unit')
    tolerance_min = fields.Float(string='Tolerance Min', digits='Product Unit')
    tolerance_max = fields.Float(string='Tolerance Max', digits='Product Unit')
    measure_success = fields.Selection(
        selection=[
            ('none', 'Pending'),
            ('pass', 'Within Tolerance'),
            ('fail', 'Out of Tolerance'),
        ],
        string='Measure Evaluation',
        compute='_compute_measure_success',
    )
    picture = fields.Image(string='Inspection Photo', max_width=1024, max_height=1024)
    note = fields.Html(string='Instructions')
    failure_message = fields.Html(string='Failure Guidance')
    additional_note = fields.Text(string='Inspector Remarks')
    reason_id = fields.Many2one('textile.quality.reason', string='Failure Reason')
    tag_ids = fields.Many2many(
        'textile.quality.tag',
        'textile_quality_check_tag_rel',
        'check_id',
        'tag_id',
        string='Tags',
    )

    alert_ids = fields.One2many(
        'textile.quality.alert',
        'check_id',
        string='Quality Alerts',
    )
    alert_count = fields.Integer(string='Alerts', compute='_compute_alert_count')

    @api.depends(
        'picking_id',
        'picking_id.partner_id',
        'picking_id.picking_type_id',
        'picking_id.move_ids.purchase_line_id.order_id',
        'production_id',
        'production_id.picking_type_id',
        'material_qc_id',
        'material_qc_id.purchase_id',
        'material_qc_id.partner_id',
    )
    def _compute_source_links(self):
        for check in self:
            po = check.picking_id.move_ids.purchase_line_id.order_id[:1]
            if not po and check.material_qc_id:
                po = check.material_qc_id.purchase_id
            check.purchase_id = po
            check.partner_id = check.picking_id.partner_id or po.partner_id or check.material_qc_id.partner_id
            check.picking_type_id = check.picking_id.picking_type_id or check.production_id.picking_type_id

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

    @api.onchange('point_id')
    def _onchange_point_id(self):
        for check in self:
            if not check.point_id:
                continue
            vals = check.point_id._prepare_check_vals({}, product=check.product_id, lot=check.lot_id)
            for fname, val in vals.items():
                if fname in check._fields and fname != 'product_id':
                    check[fname] = val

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
            reason_txt = f' ({check.reason_id.display_name})' if check.reason_id else ''
            check.message_post(
                body=_('Quality Check marked as Failed%s by %s.', reason_txt, self.env.user.display_name)
            )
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
        alert = self.env['textile.quality.alert'].create({
            'title': _('%s: %s', self.name, self.title or (self.product_id.display_name if self.product_id else _('Quality Issue'))),
            'stage_id': default_stage.id,
            'team_id': self.team_id.id,
            'company_id': self.company_id.id,
            'reason_id': self.reason_id.id or (self.point_id.reason_id.id if self.point_id else False),
            'tag_ids': [Command.set(self.tag_ids.ids)],
            'product_id': self.product_id.id,
            'lot_id': self.lot_id.id,
            'partner_id': self.partner_id.id,
            'purchase_id': self.purchase_id.id,
            'picking_id': self.picking_id.id,
            'production_id': self.production_id.id,
            'check_id': self.id,
            'material_qc_id': self.material_qc_id.id,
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
                ('is_blocking', '=', True),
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
