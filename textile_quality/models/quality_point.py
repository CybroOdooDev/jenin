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
import random
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError


class TextileQualityPoint(models.Model):
    """Quality control point defining triggers and tolerances for checks."""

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
        default=lambda self: self.env._('New'),
    )
    title = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    team_id = fields.Many2one(
        'textile.quality.team',
        required=True,
        default=lambda self: self._default_team_id(),
        tracking=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Responsible',
        tracking=True,
        check_company=True,
    )

    apply_on = fields.Selection(
        selection=[
            ('product', 'Products'),
            ('category', 'Categories'),
        ],
        string='Apply to',
        default='product',
        required=True,
        tracking=True,
    )
    product_ids = fields.Many2many(
        'product.product',
        'textile_quality_point_product_rel',
        'point_id',
        'product_id',
        string='Products',
        help='Leave empty to apply to all products.',
    )
    product_category_ids = fields.Many2many(
        'product.category',
        'textile_quality_point_categ_rel',
        'point_id',
        'categ_id',
        string='Categories',
    )
    picking_type_ids = fields.Many2many(
        'stock.picking.type',
        'textile_quality_point_picking_type_rel',
        'point_id',
        'picking_type_id',
        string='Operations',
        required=True,
        help='Select Receipts, Internal Transfers, Delivery Orders, or Manufacturing operations.',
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
        tracking=True,
    )
    control_frequency = fields.Selection(
        selection=[
            ('all', 'All'),
            ('random', 'Randomly'),
            ('periodic', 'Periodically'),
        ],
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

    test_type = fields.Selection(
        selection=[
            ('instructions', 'Instructions'),
            ('picture', 'Take a Picture'),
            ('passfail', 'Pass - Fail'),
            ('measure', 'Measure'),
        ],
        string='Type',
        default='passfail',
        required=True,
        tracking=True,
    )
    norm = fields.Float(default=0.0, digits='Product Unit')
    norm_unit = fields.Char()
    tolerance_min = fields.Float(default=0.0, digits='Product Unit')
    tolerance_max = fields.Float(default=0.0, digits='Product Unit')

    note = fields.Html(string='Instructions')
    failure_message = fields.Html(string='Message If Failure')
    notes = fields.Text()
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

    @api.onchange('apply_on')
    def _onchange_apply_on(self):
        for point in self:
            if point.apply_on == 'product':
                point.product_category_ids = False
            else:
                point.product_ids = False

    @api.constrains('control_frequency', 'random_percentage', 'periodic_frequency')
    def _check_frequency_values(self):
        for point in self:
            if point.control_frequency == 'random' and not 0.0 < point.random_percentage <= 100.0:
                raise ValidationError(self.env._('Random Control Percentage must be between 0 and 100.'))
            if point.control_frequency == 'periodic' and point.periodic_frequency <= 0:
                raise ValidationError(self.env._('Periodic frequency must be greater than zero.'))

    @api.constrains('test_type', 'tolerance_min', 'tolerance_max')
    def _check_measure_tolerances(self):
        for point in self:
            if point.test_type == 'measure' and point.tolerance_max < point.tolerance_min:
                raise ValidationError(self.env._('Tolerance Max cannot be smaller than Tolerance Min.'))

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequence numbers to new control points."""
        sequence_model = self.env['ir.sequence']
        cleaned_vals_list = []
        for vals in vals_list:
            vals_copy = dict(vals)
            if vals_copy.get('name', self.env._('New')) == self.env._('New'):
                vals_copy['name'] = sequence_model.next_by_code('textile.quality.point') or self.env._('New')
            cleaned_vals_list.append(vals_copy)
        return super().create(cleaned_vals_list)

    def _product_matches(self, product):
        self.ensure_one()
        if not product:
            return False
        if self.apply_on == 'category':
            if not self.product_category_ids:
                return True
            return bool(self.env['product.category'].search([
                ('id', '=', product.categ_id.id),
                ('id', 'child_of', self.product_category_ids.ids),
            ], limit=1))
        if not self.product_ids:
            return True
        return product in self.product_ids

    def _should_trigger(self):
        self.ensure_one()
        if self.control_frequency == 'all':
            return True
        if self.control_frequency == 'random':
            return random.uniform(0.0, 100.0) <= self.random_percentage
        last_check = self.env['textile.quality.check'].sudo().search(
            [('point_id', '=', self.id)],
            order='id desc',
            limit=1,
        )
        if not last_check:
            return True
        last_dt = last_check.control_date or last_check.create_date
        days_map = {'day': 1, 'week': 7, 'month': 30}
        delta = timedelta(days=self.periodic_frequency * days_map.get(self.periodic_unit or 'day', 1))
        return fields.Datetime.now() >= last_dt + delta

    def _prepare_check_vals(self, base_vals, product=False, lot=False):
        self.ensure_one()
        vals = dict(base_vals)
        vals.update({
            'point_id': self.id,
            'title': self.title,
            'team_id': self.team_id.id,
            'user_id': self.user_id.id,
            'company_id': self.company_id.id,
            'test_type': self.test_type,
            'note': self.note,
        })
        if product:
            vals['product_id'] = product.id
        if lot:
            vals['lot_ids'] = [Command.set([lot.id])]
        return vals

    @api.model
    def _generate_checks_for_moves(
        self,
        owner_vals,
        moves,
        picking_type,
        company,
        existing_checks=None,
        owner=None,
    ):
        """Create quality checks from active Control Points matching moves."""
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

        existing_keys = set()
        existing_ml_keys = set()
        for c in (existing_checks or Check):
            if c.point_id:
                existing_keys.add((c.point_id.id, c.product_id.id or False, c.lot_ids[:1].id or False))
                if c.move_line_id:
                    existing_ml_keys.add((c.point_id.id, c.move_line_id.id))

        decided_points = owner.quality_random_point_ids if owner else self.browse()
        rolled_points = self.browse()
        vals_list = []
        active_moves = moves.filtered(lambda m: m.state != 'cancel' and m.product_id)
        for point in points:
            matching_moves = active_moves.filtered(lambda m, pt=point: pt._product_matches(m.product_id))
            if not matching_moves:
                continue

            candidates = []
            if point.measure_on == 'operation':
                products = matching_moves.mapped('product_id')
                rep_product = products[0] if len(products) == 1 else False
                total_qty = sum(matching_moves.mapped('product_uom_qty'))
                candidates.append((rep_product, False, False, matching_moves[0], total_qty))
            elif point.measure_on == 'product':
                for product in matching_moves.mapped('product_id'):
                    prod_moves = matching_moves.filtered(lambda m, p=product: m.product_id == p)
                    candidates.append(
                        (product, False, False, prod_moves[0], sum(prod_moves.mapped('product_uom_qty'))),
                    )
            else:
                for move in matching_moves:
                    if move.move_line_ids:
                        for ml in move.move_line_ids:
                            qty = ml.quantity or getattr(ml, 'quantity_product_uom', 0.0) or move.product_uom_qty
                            candidates.append((ml.product_id, ml.lot_id, ml, move, qty))
                    else:
                        lot = move.lot_ids[:1] if hasattr(move, 'lot_ids') else False
                        candidates.append((move.product_id, lot, False, move, move.product_uom_qty))

            triggered_point = any(c.point_id == point for c in (existing_checks or Check))
            for product, lot, move_line, _move, qty in candidates:
                if point.measure_on == 'move_line' and move_line:
                    ml_key = (point.id, move_line.id)
                    if ml_key in existing_ml_keys:
                        continue
                    placeholder = (existing_checks or Check).filtered(
                        lambda c, pt=point, p=product, lt=lot: (
                            c.point_id == pt
                            and c.product_id == p
                            and not c.move_line_id
                            and (not c.lot_ids or lt in c.lot_ids)
                        ),
                    )[:1]
                    if placeholder:
                        upd_vals = {'move_line_id': move_line.id, 'qty_tested': qty}
                        if lot:
                            upd_vals['lot_ids'] = [Command.set([lot.id])]
                        placeholder.sudo().write(upd_vals)
                        existing_ml_keys.add(ml_key)
                        existing_keys.add((point.id, product.id if product else False, lot.id if lot else False))
                        continue
                    existing_ml_keys.add(ml_key)
                else:
                    key = (point.id, product.id if product else False, lot.id if lot else False)
                    if key in existing_keys:
                        continue
                    if lot and (point.id, product.id if product else False, False) in existing_keys:
                        existing_unlot = (existing_checks or Check).filtered(
                            lambda c, pt=point, p=product: c.point_id == pt and c.product_id == p and not c.lot_ids,
                        )[:1]
                        if existing_unlot:
                            existing_unlot.sudo().write({'lot_ids': [Command.set([lot.id])]})
                            existing_keys.add(key)
                            continue
                    existing_keys.add(key)
                if not triggered_point:
                    if point.control_frequency == 'random' and owner:
                        if point in decided_points:
                            break
                        rolled_points |= point
                    if not point._should_trigger():
                        break
                    triggered_point = True
                base_vals = dict(owner_vals, qty_tested=qty)
                if move_line:
                    base_vals['move_line_id'] = move_line.id
                vals_list.append(
                    point._prepare_check_vals(
                        base_vals,
                        product=product,
                        lot=lot,
                    ),
                )

        if rolled_points:
            owner.sudo().write({
                'quality_random_point_ids': [Command.link(point.id) for point in rolled_points],
            })
        if not vals_list:
            return Check
        return Check.sudo().create(vals_list)

    def action_view_checks(self):
        """Open quality checks generated by this control point."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id(
            'textile_quality.textile_quality_check_action',
        )
        action['domain'] = [('point_id', '=', self.id)]
        action['context'] = {'default_point_id': self.id}
        return action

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
    def _load_demo_data(self):
        """Load demo control points, quality checks, and alerts."""
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)],
            order='sequence, id',
            limit=1,
        )
        if not warehouse:
            return
        lab_team = self.env.ref('textile_quality.quality_team_lab')
        main_team = self.env.ref('textile_quality.quality_team_main')
        yarn = self.env.ref('textile_base.demo_material_yarn').product_variant_id
        poplin = self.env.ref('textile_base.demo_material_poplin').product_variant_id
        greige = self.env.ref('textile_base.demo_material_greige').product_variant_id
        lotus = self.env.ref('textile_base.demo_partner_supplier_lotus')
        shade_reason = self.env.ref('textile_quality.reason_shade_variation')
        shade_tag = self.env.ref('textile_quality.quality_tag_shade_hold')
        supplier_tag = self.env.ref('textile_quality.quality_tag_supplier')

        if warehouse.in_type_id:
            self._ensure_demo_record(
                'textile.quality.point',
                'textile_quality.demo_qcp_fabric_gsm',
                {
                    'title': 'Finished Fabric GSM Tolerance Check',
                    'apply_on': 'product',
                    'team_id': lab_team.id,
                    'product_ids': [Command.set([poplin.id])],
                    'picking_type_ids': [Command.set([warehouse.in_type_id.id])],
                    'measure_on': 'move_line',
                    'control_frequency': 'all',
                    'test_type': 'measure',
                    'norm': 120.0,
                    'norm_unit': 'GSM',
                    'tolerance_min': 115.0,
                    'tolerance_max': 125.0,
                    'note': '<p>Measure sample GSM for incoming Dyed Poplin Fabric rolls (115 - 125 GSM).</p>',
                },
            )

        if warehouse.manu_type_id:
            self._ensure_demo_record(
                'textile.quality.point',
                'textile_quality.demo_qcp_knitting_gsm',
                {
                    'title': 'In-Process Greige Knitting GSM Check',
                    'apply_on': 'product',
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
                    'note': '<p>Verify target GSM (174 - 186 GSM) before closing Greige Manufacturing Orders.</p>',
                },
            )

        failed_yarn_check, check_created = self._ensure_demo_record(
            'textile.quality.check',
            'textile_quality.demo_qc_yarn_moisture',
            {
                'title': 'Yarn Moisture Check (YRN-LOT-77)',
                'team_id': lab_team.id,
                'product_id': yarn.id,
                'qty_tested': 200.0,
                'test_type': 'passfail',
                'additional_note': (
                    'Cones from YRN-LOT-77 measured 9.2% moisture '
                    '(above 8.5% max) with shade variation.'
                ),
            },
        )
        if check_created:
            failed_yarn_check.do_fail()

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
                'partner_id': lotus.id,
                'check_id': failed_yarn_check.id,
                'description': 'Measured 9.2% moisture and visible shade variation on 40 kg cones.',
                'action_corrective': 'Segregated 40 kg non-conforming cones and returned to Lotus Dyeing & Fabrics.',
                'action_preventive': 'Require vendor pre-dispatch shade band and moisture certificate before shipment.',
            },
        )
