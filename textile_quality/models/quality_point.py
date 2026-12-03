# -*- coding: utf-8 -*-
from datetime import timedelta
import random

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TextileQualityPoint(models.Model):
    _name = 'textile.quality.point'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Quality Control Point'
    _order = 'sequence, id'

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
    title = fields.Char(string='Title', required=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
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

    # Triggers & Scope
    product_ids = fields.Many2many(
        'product.product',
        'textile_quality_point_product_rel',
        'point_id',
        'product_id',
        string='Products',
        help='Leave empty (along with Categories and Material Type) to apply to all products.',
    )
    product_category_ids = fields.Many2many(
        'product.category',
        'textile_quality_point_categ_rel',
        'point_id',
        'categ_id',
        string='Product Categories',
    )
    material_type = fields.Selection(
        selection=[
            ('yarn', 'Yarn'),
            ('greige_fabric', 'Greige Fabric'),
            ('finished_fabric', 'Finished Fabric'),
            ('dyes_chemicals', 'Dyes & Chemicals'),
            ('trims', 'Trims & Accessories'),
            ('packaging', 'Packaging'),
            ('other', 'Other Material'),
        ],
        string='Material Type',
        help='Optional textile material category filter.',
    )
    picking_type_ids = fields.Many2many(
        'stock.picking.type',
        'textile_quality_point_picking_type_rel',
        'point_id',
        'picking_type_id',
        string='Operation Types',
        required=True,
        help='Select Receipts, Internal Transfers, Delivery Orders, or Manufacturing operations.',
    )
    measure_on = fields.Selection(
        selection=[
            ('operation', 'Operation'),
            ('product', 'Product'),
            ('move_line', 'Quantity / Lot'),
        ],
        string='Control Per',
        default='product',
        required=True,
        tracking=True,
    )
    control_frequency = fields.Selection(
        selection=[
            ('all', 'All'),
            ('random', 'Randomly'),
            ('periodic', 'Periodically'),
        ],
        string='Control Frequency',
        default='all',
        required=True,
        tracking=True,
    )
    random_percentage = fields.Float(string='Control Percentage (%)', default=20.0)
    periodic_frequency = fields.Integer(string='Every', default=1)
    periodic_unit = fields.Selection(
        selection=[
            ('day', 'Days'),
            ('week', 'Weeks'),
            ('month', 'Months'),
        ],
        string='Period Unit',
        default='day',
    )
    last_check_date = fields.Datetime(string='Last Triggered', readonly=True, copy=False)
    is_blocking = fields.Boolean(
        string='Blocking Check',
        default=True,
        help='Prevent transfer validation or MO completion while generated checks remain pending.',
    )

    # Check Type & Tolerances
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
    norm = fields.Float(string='Target Norm', default=0.0, digits='Product Unit')
    norm_unit = fields.Char(string='Norm Unit')
    tolerance_min = fields.Float(string='Tolerance Min', default=0.0, digits='Product Unit')
    tolerance_max = fields.Float(string='Tolerance Max', default=0.0, digits='Product Unit')

    reason_id = fields.Many2one('textile.quality.reason', string='Default Failure Reason')
    note = fields.Html(string='Instructions')
    failure_message = fields.Html(string='If Failed Message')
    check_count = fields.Integer(string='Quality Checks', compute='_compute_check_count')

    def _compute_check_count(self):
        Check = self.env['textile.quality.check']
        counts = {
            point.id: count
            for point, count in Check._read_group(
                [('point_id', 'in', self.ids)],
                ['point_id'],
                ['__count'],
            )
        }
        for point in self:
            point.check_count = counts.get(point.id, 0)

    @api.constrains('control_frequency', 'random_percentage', 'periodic_frequency')
    def _check_frequency_values(self):
        for point in self:
            if point.control_frequency == 'random' and not (0.0 < point.random_percentage <= 100.0):
                raise ValidationError(_('Random Control Percentage must be between 0 and 100.'))
            if point.control_frequency == 'periodic' and point.periodic_frequency <= 0:
                raise ValidationError(_('Periodic frequency must be greater than zero.'))

    @api.constrains('test_type', 'tolerance_min', 'tolerance_max')
    def _check_measure_tolerances(self):
        for point in self:
            if point.test_type == 'measure' and point.tolerance_max < point.tolerance_min:
                raise ValidationError(_('Tolerance Max cannot be smaller than Tolerance Min.'))

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = Sequence.next_by_code('textile.quality.point') or _('New')
        return super().create(vals_list)

    def _product_matches(self, product):
        self.ensure_one()
        if not product:
            return False
        has_filters = bool(self.product_ids or self.product_category_ids or self.material_type)
        if not has_filters:
            return True
        if self.product_ids and product in self.product_ids:
            return True
        if self.product_category_ids:
            matched_categ = self.env['product.category'].search([
                ('id', '=', product.categ_id.id),
                ('id', 'child_of', self.product_category_ids.ids),
            ], limit=1)
            if matched_categ:
                return True
        if self.material_type and product.product_tmpl_id.material_type == self.material_type:
            return True
        return False

    def _should_trigger(self, update_periodic=True):
        self.ensure_one()
        if self.control_frequency == 'all':
            return True
        if self.control_frequency == 'random':
            return random.uniform(0.0, 100.0) <= self.random_percentage
        now = fields.Datetime.now()
        if not self.last_check_date:
            if update_periodic:
                self.sudo().last_check_date = now
            return True
        days_map = {'day': 1, 'week': 7, 'month': 30}
        delta = timedelta(days=self.periodic_frequency * days_map.get(self.periodic_unit or 'day', 1))
        if now >= self.last_check_date + delta:
            if update_periodic:
                self.sudo().last_check_date = now
            return True
        return False

    def _prepare_check_vals(self, base_vals, product=False, lot=False):
        self.ensure_one()
        vals = dict(base_vals)
        vals.update({
            'point_id': self.id,
            'title': self.title,
            'team_id': self.team_id.id,
            'company_id': self.company_id.id,
            'test_type': self.test_type,
            'is_blocking': self.is_blocking,
            'norm': self.norm,
            'norm_unit': self.norm_unit,
            'tolerance_min': self.tolerance_min,
            'tolerance_max': self.tolerance_max,
            'reason_id': self.reason_id.id,
            'note': self.note,
            'failure_message': self.failure_message,
        })
        if product:
            vals['product_id'] = product.id
        if lot:
            vals['lot_id'] = lot.id
        return vals

    @api.model
    def _generate_checks_for_moves(
        self,
        owner_vals,
        moves,
        picking_type,
        company,
        existing_checks=None,
    ):
        """Create Enterprise quality checks from active Control Points matching moves."""
        Check = self.env['textile.quality.check']
        if not picking_type or not moves:
            return Check

        points = self.sudo().search([
            ('active', '=', True),
            ('picking_type_ids', 'in', [picking_type.id]),
            ('company_id', '=', company.id),
        ], order='sequence, id')
        if not points:
            return Check

        existing_keys = {
            (c.point_id.id, c.product_id.id or False, c.lot_id.id or False)
            for c in (existing_checks or Check)
            if c.point_id
        }

        vals_list = []
        active_moves = moves.filtered(lambda m: m.state != 'cancel' and m.product_id)
        for point in points:
            matching_moves = active_moves.filtered(lambda m: point._product_matches(m.product_id))
            if not matching_moves:
                continue

            candidates = []
            if point.measure_on == 'operation':
                products = matching_moves.mapped('product_id')
                rep_product = products[0] if len(products) == 1 else False
                total_qty = sum(matching_moves.mapped('product_uom_qty'))
                candidates.append((rep_product, False, matching_moves[0], total_qty))
            elif point.measure_on == 'product':
                for product in matching_moves.mapped('product_id'):
                    prod_moves = matching_moves.filtered(lambda m: m.product_id == product)
                    candidates.append((product, False, prod_moves[0], sum(prod_moves.mapped('product_uom_qty'))))
            else:
                for move in matching_moves:
                    if move.move_line_ids:
                        for ml in move.move_line_ids:
                            qty = ml.quantity or getattr(ml, 'quantity_product_uom', 0.0) or move.product_uom_qty
                            candidates.append((ml.product_id, ml.lot_id, move, qty))
                    else:
                        lot = move.lot_ids[:1] if hasattr(move, 'lot_ids') else False
                        candidates.append((move.product_id, lot, move, move.product_uom_qty))

            for product, lot, move, qty in candidates:
                key = (point.id, product.id if product else False, lot.id if lot else False)
                if key in existing_keys:
                    continue
                if lot and (point.id, product.id if product else False, False) in existing_keys:
                    existing_unlot = (existing_checks or Check).filtered(
                        lambda c: c.point_id == point and c.product_id == product and not c.lot_id
                    )[:1]
                    if existing_unlot:
                        existing_unlot.sudo().write({'lot_id': lot.id})
                        existing_keys.add(key)
                        continue
                if not point._should_trigger():
                    continue
                existing_keys.add(key)
                base_vals = dict(owner_vals, move_id=move.id, qty_tested=qty)
                vals_list.append(
                    point._prepare_check_vals(
                        base_vals,
                        product=product,
                        lot=lot,
                    )
                )

        if not vals_list:
            return Check
        return Check.sudo().create(vals_list)

    def action_view_checks(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id(
            'textile_quality.textile_quality_check_action'
        )
        action['domain'] = [('point_id', '=', self.id)]
        action['context'] = {'default_point_id': self.id}
        return action
