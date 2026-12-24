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
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class TextileQualityCheck(models.Model):
    """Quality check execution record linked to transfers or manufacturing."""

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
        default=lambda self: self.env._('New'),
    )
    point_id = fields.Many2one(
        'textile.quality.point',
        string='Control Point',
        ondelete='set null',
        check_company=True,
        index=True,
    )
    title = fields.Char(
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
    control_date = fields.Datetime(readonly=True, copy=False, tracking=True)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    team_id = fields.Many2one(
        'textile.quality.team',
        required=True,
        compute='_compute_team_id',
        store=True,
        readonly=False,
        default=lambda self: self._default_team_id(),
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
        domain="[('type', '=', 'consu')]",
        check_company=True,
        index=True,
    )
    picking_id = fields.Many2one(
        'stock.picking',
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
        default='passfail',
        required=True,
        compute='_compute_test_type',
        store=True,
        readonly=False,
        tracking=True,
    )

    measure = fields.Float(default=0.0, digits='Product Unit', tracking=True)
    quality_rate = fields.Float(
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
        compute='_compute_measure_success',
        store=True,
        readonly=True,
    )
    norm_unit = fields.Char(related='point_id.norm_unit', readonly=True)
    tolerance_min = fields.Float(
        string='Min Tolerance',
        digits='Product Unit',
        compute='_compute_tolerances',
        store=True,
        readonly=False,
    )
    tolerance_max = fields.Float(
        string='Max Tolerance',
        digits='Product Unit',
        compute='_compute_tolerances',
        store=True,
        readonly=False,
    )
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

    picture = fields.Binary(attachment=True)
    note = fields.Html(compute='_compute_note', store=True, readonly=False)
    failure_message = fields.Html(related='point_id.failure_message', readonly=True)
    additional_note = fields.Text()
    failure_location_id = fields.Many2one('stock.location', check_company=True)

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

    @api.depends('point_id', 'point_id.tolerance_min', 'point_id.tolerance_max')
    def _compute_tolerances(self):
        """Copy allowed range from the control point while check is pending."""
        for check in self:
            if check.point_id and check.quality_state == 'none':
                check.tolerance_min = check.point_id.tolerance_min
                check.tolerance_max = check.point_id.tolerance_max
            else:
                check.tolerance_min = check.tolerance_min
                check.tolerance_max = check.tolerance_max

    def _has_tolerance_range(self):
        """Return False when a manual check has no usable range yet."""
        self.ensure_one()
        return self.tolerance_min <= self.tolerance_max and bool(
            self.point_id or self.tolerance_min or self.tolerance_max,
        )

    @api.constrains('test_type', 'tolerance_min', 'tolerance_max')
    def _check_measure_tolerances(self):
        for check in self:
            if check.test_type == 'measure' and check.tolerance_max < check.tolerance_min:
                raise ValidationError(self.env._('Max Tolerance cannot be smaller than Min Tolerance.'))

    @api.depends('move_line_id.lot_id')
    def _compute_lot_line_id(self):
        for check in self:
            check.lot_line_id = check.move_line_id.lot_id

    @api.depends('quality_state')
    def _compute_quality_rate(self):
        for check in self:
            check.quality_rate = 100.0 if check.quality_state == 'pass' else 0.0

    @api.depends('test_type', 'measure', 'tolerance_min', 'tolerance_max', 'quality_state', 'point_id')
    def _compute_measure_success(self):
        for check in self:
            if check.test_type != 'measure':
                check.measure_success = 'none'
                continue
            if check.quality_state == 'none' and (not check.measure or not check._has_tolerance_range()):
                check.measure_success = 'none'
            elif check.tolerance_min <= check.measure <= check.tolerance_max:
                check.measure_success = 'pass'
            else:
                check.measure_success = 'fail'

    @api.depends('test_type', 'measure_success', 'failure_message')
    def _compute_warning_message(self):
        for check in self:
            if check.test_type == 'measure' and check.measure_success == 'fail':
                check.warning_message = self.env._('Measured value is outside tolerance.')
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

    @api.depends('alert_ids')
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
        """Assign sequence numbers to new quality checks."""
        sequence_model = self.env['ir.sequence']
        cleaned_vals_list = []
        for vals in vals_list:
            vals_copy = dict(vals)
            if vals_copy.get('name', self.env._('New')) == self.env._('New'):
                vals_copy['name'] = sequence_model.next_by_code('textile.quality.check') or self.env._('New')
            cleaned_vals_list.append(vals_copy)
        return super().create(cleaned_vals_list)

    def _check_quality_group(self, xmlid, action):
        """Ensure only members of the given quality group decide checks."""
        if not self.env.su and not self.env.user.has_group(xmlid):
            raise AccessError(self.env._(
                'Only %(group)s users can %(action)s quality checks.',
                group=self.env.ref(xmlid).name,
                action=action,
            ))

    def _set_result_state(self, state):
        self._check_quality_group(
            'textile_quality.group_textile_qc_inspector',
            self.env._('pass') if state == 'pass' else self.env._('fail'),
        )
        missing_picture = self.filtered(lambda c: c.test_type == 'picture' and not c.picture)
        if missing_picture:
            raise UserError(self.env._(
                'Please attach a picture before passing or failing %(checks)s.',
                checks=', '.join(missing_picture.mapped(lambda c: c.title or c.name)),
            ))
        now = fields.Datetime.now()
        for check in self:
            check.write({
                'quality_state': state,
                'user_id': check.user_id.id or self.env.user.id,
                'control_date': now,
            })

    def do_pass(self):
        """Mark the selected quality checks as passed."""
        self._set_result_state('pass')
        for check in self:
            check.message_post(
                body=self.env._('Quality Check marked as Passed by %(user)s.', user=self.env.user.display_name),
            )
        return True

    def do_fail(self):
        """Mark the selected quality checks as failed."""
        self._set_result_state('fail')
        for check in self:
            check.message_post(
                body=self.env._('Quality Check marked as Failed by %(user)s.', user=self.env.user.display_name),
            )
        return True

    def do_measure(self):
        """Automatically pass or fail based on configured numeric tolerance."""
        for check in self:
            if check.test_type != 'measure':
                raise UserError(self.env._('Auto-evaluation applies only to Measure checks.'))
            if not check._has_tolerance_range():
                raise UserError(self.env._(
                    'Please set the allowed tolerance range for %(check)s before validating the measurement.',
                    check=check.title or check.name,
                ))
            if check.tolerance_min <= check.measure <= check.tolerance_max:
                check.do_pass()
            else:
                check.do_fail()
        return True

    def do_reset_to_todo(self):
        """Reset completed quality checks back to To Do."""
        self._check_quality_group('textile_quality.group_textile_qc_manager', self.env._('reset'))
        self.write({'quality_state': 'none', 'control_date': False})
        return True

    def action_create_alert(self):
        """Create and open a quality alert linked to this check."""
        self.ensure_one()
        default_stage = self.env['textile.quality.alert.stage'].search([], order='sequence, id', limit=1)
        lot = self.lot_line_id or self.lot_ids[:1]
        issue_label = self.title or (
            self.product_id.display_name if self.product_id else self.env._('Quality Issue')
        )
        alert = self.env['textile.quality.alert'].create({
            'title': self.env._('%(name)s: %(issue)s', name=self.name, issue=issue_label),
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
            'name': self.env._('Quality Alert'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.quality.alert',
            'view_mode': 'form',
            'res_id': alert.id,
        }

    def action_view_alerts(self):
        """Open quality alerts linked to this check."""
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
        """Aggregate check counts and alert counts by parent FK."""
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
    def _assert_no_pending_blocking_checks(self, records, fk_field, blocking=None):
        """Raise if a record still has pending blocking checks."""
        for rec in records:
            pending = self.sudo().search([
                (fk_field, '=', rec.id),
                ('quality_state', '=', 'none'),
            ])
            if blocking:
                pending = blocking(rec, pending)
            if pending:
                raise UserError(self.env._(
                    'Please complete pending quality checks for %(record)s before proceeding: %(checks)s',
                    record=rec.display_name,
                    checks=', '.join(pending.mapped('name')),
                ))

    @api.model
    def _action_open_origin_checks(self, checks, domain, default_ctx=None, only_pending=False):
        target = checks.filtered(lambda c: c.quality_state == 'none') if only_pending else checks
        action = self.env['ir.actions.actions']._for_xml_id(
            'textile_quality.textile_quality_check_action',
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
            'name': self.env._('Quality Alert'),
            'type': 'ir.actions.act_window',
            'res_model': 'textile.quality.alert',
            'view_mode': 'form',
            'res_id': alert.id,
        }
