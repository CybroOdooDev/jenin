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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import logging
import math
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

WEAVING_OPERATION_XML_IDS = (
    'textile_weaving.operation_warping',
    'textile_weaving.operation_sizing',
    'textile_weaving.operation_weaving',
)


class TextileProductionPlanning(models.Model):
    _name = 'textile.production.planning'
    _description = 'Weaving Planning'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        help='Unique sequence reference for the production planning record.',
    )

    planning_date = fields.Date(
        default=fields.Date.context_today,
        required=True,
        help='Date on which the production planning is scheduled.',
    )

    fabric_id = fields.Many2one(
        'product.product',
        required=True,
        tracking=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'greige_fabric')],
        context={'default_is_material': True, 'default_material_type': 'greige_fabric'},
        help='Fabric material to be produced from this production plan.',
    )

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        tracking=True,
        help='Fabric type used to assign matching work centers when confirming.',
    )

    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
        help='Company associated with this production planning record.',
    )

    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sales Order',
        readonly=True,
        copy=False,
    )

    sale_line_id = fields.Many2one(
        'sale.order.line',
        string='Sales Order Line',
        readonly=True,
        copy=False,
    )

    total_ends = fields.Integer(
        compute='_compute_total_ends',
        store=True,
        help='Total number of warp ends summed across all warp yarn lines.',
    )

    total_warp_qty = fields.Float(
        compute='_compute_yarn_totals',
        store=True,
        help='Total required warp yarn quantity summed across warp lines.',
    )

    total_weft_qty = fields.Float(
        compute='_compute_yarn_totals',
        store=True,
        help='Total required weft yarn quantity summed across weft lines.',
    )

    planned_length = fields.Float(
        tracking=True,
        help='Planned warp length to be produced, used as the manufacturing order quantity.',
    )

    planned_length_uom_id = fields.Many2one(
        'uom.uom',
        string='Length UoM',
        default=lambda self: self.env.ref('uom.product_uom_meter', raise_if_not_found=False),
        help='Unit of measure for the planned warp length.',
    )

    line_ids = fields.One2many(
        'textile.production.planning.line',
        'planning_id',
        string='Warp Yarn Details',
        help='Warp yarn lines detailing the yarns, ends, lengths, and quantities required.',
    )

    weft_line_ids = fields.One2many(
        'textile.production.planning.weft.line',
        'planning_id',
        string='Weft Yarn Details',
        copy=True,
        help='Weft yarn lines detailing the weft yarns and quantities for construction.',
    )

    weave_structure = fields.Selection([
        ('plain', 'Plain'),
        ('twill', 'Twill'),
        ('satin', 'Satin'),
    ], tracking=True,
        help='Weave pattern structure of the planned fabric.')

    epi = fields.Float(
        string='EPI',
        help='Ends per inch in the warp direction.',
    )

    ppi = fields.Float(
        string='PPI',
        help='Picks per inch in the weft direction.',
    )

    reed = fields.Char(
        help='Reed count or denting specification.',
    )

    fabric_width = fields.Float(
        string='Width',
        help='Target fabric width.',
    )

    fabric_width_uom = fields.Selection([
        ('inch', 'Inches'),
        ('cm', 'cm'),
    ], string='Width Unit', default='inch',
        help='Unit of measure for target fabric width.')

    gsm = fields.Float(
        string='GSM',
        help='Target fabric weight in grams per square meter.',
    )

    creel_capacity = fields.Integer(
        help='Maximum number of ends/cones supported per creel.',
    )

    number_of_beams = fields.Integer(
        compute='_compute_warping_plan_totals',
        store=True,
        readonly=False,
        help='Total number of warper/section beams planned.',
    )

    ends_per_beam = fields.Integer(
        string='Ends / Beam',
        compute='_compute_warping_plan_totals',
        store=True,
        readonly=False,
        help='Average warp ends per beam.',
    )

    beam_length = fields.Float(
        compute='_compute_warping_plan_totals',
        store=True,
        readonly=False,
        help='Planned warp length per beam in the planning length unit.',
    )

    beam_line_ids = fields.One2many(
        'textile.production.planning.beam',
        'planning_id',
        string='Beam / Section Breakdown',
        copy=True,
        help='Per-beam and section breakdown for warping.',
    )

    sizing_pickup_percent = fields.Float(
        string='Chemical Pickup %',
        help='Target size pickup percentage on warp yarn weight.',
    )

    sizing_line_ids = fields.One2many(
        'textile.production.planning.sizing.line',
        'planning_id',
        string='Sizing Recipe / Chemicals',
        copy=True,
        help='Sizing chemicals and materials consumed on the manufacturing order.',
    )

    operation_line_ids = fields.One2many(
        'textile.production.planning.operation',
        'planning_id',
        string='Operations',
        copy=True,
        default=lambda self: self._default_operation_line_ids(),
        help='Operations to be created on the manufacturing order in sequence order.',
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Weaving Order',
        readonly=True,
        copy=False,
        tracking=True,
        help='Manufacturing order created when this production plan is confirmed.',
    )

    production_ids = fields.One2many(
        'mrp.production',
        'production_planning_id',
        string='Weaving Orders',
        readonly=True,
        help='All manufacturing orders (including split batches) linked to this plan.',
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_material', 'Waiting for Materials'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled')
    ], default='draft', string='Status', tracking=True,
        help='Current status of the production planning workflow.')

    production_count = fields.Integer(
        string="Weaving Order Count",
        compute="_compute_production_count",
        help="Number of manufacturing orders linked to this production plan.",
    )

    purchase_ids = fields.One2many(
        'purchase.order',
        'production_planning_id',
        string='Purchase Orders',
        readonly=True,
        help='Purchase orders generated for yarn shortages in this production plan.',
    )

    purchase_count = fields.Integer(
        string="Purchase Orders",
        compute="_compute_purchase_count",
        help="Number of purchase orders linked to this production plan.",
    )

    requisition_ids = fields.One2many(
        'textile.material.requisition',
        'production_planning_id',
        string='Material Requisitions',
        readonly=True,
    )

    requisition_count = fields.Integer(
        string='Material Requisitions',
        compute='_compute_requisition_count',
    )

    use_material_requisition = fields.Boolean(
        compute='_compute_use_material_requisition',
    )

    is_batch_assignment_enabled = fields.Boolean(
        string='Batch Assignment Enabled',
        compute='_compute_is_batch_assignment_enabled',
    )

    @api.model
    def _get_stage_from_operation(self, operation):
        if not operation:
            return 'other'
        stage_by_xml = {
            'textile_weaving.operation_warping': 'warping',
            'textile_weaving.operation_sizing': 'sizing',
            'textile_weaving.operation_weaving': 'weaving',
        }
        for xml_id, stage in stage_by_xml.items():
            ref_op = self.env.ref(xml_id, raise_if_not_found=False)
            if ref_op and ref_op == operation:
                return stage
        name = (operation.name or '').lower()
        if 'warp' in name:
            return 'warping'
        if 'siz' in name:
            return 'sizing'
        if 'weav' in name or 'loom' in name:
            return 'weaving'
        return 'other'

    @api.model
    def _default_operation_line_ids(self):
        commands = []
        for xml_id in WEAVING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation:
                continue
            commands.append(fields.Command.create({
                'sequence': operation.sequence,
                'stage': self._get_stage_from_operation(operation),
                'operation_id': operation.id,
                'name': operation.name,
                'workcenter_id': operation.workcenter_id.id if operation.workcenter_id else False,
                'duration_expected': operation.time_cycle or operation.time_cycle_manual,
            }))
        return commands

    @api.depends(
        'total_ends',
        'creel_capacity',
        'planned_length',
        'beam_line_ids',
        'beam_line_ids.line_type',
        'beam_line_ids.ends',
    )
    def _compute_warping_plan_totals(self):
        for record in self:
            beam_only_lines = record.beam_line_ids.filtered(
                lambda b: b.line_type == 'beam'
            )
            if beam_only_lines:
                record.number_of_beams = len(beam_only_lines)
                total_beam_ends = sum(beam_only_lines.mapped('ends'))
                record.ends_per_beam = (
                    math.ceil(total_beam_ends / len(beam_only_lines))
                    if total_beam_ends > 0
                    else 0
                )
            elif record.total_ends > 0 and record.creel_capacity > 0:
                beams = math.ceil(record.total_ends / record.creel_capacity)
                record.number_of_beams = beams
                record.ends_per_beam = math.ceil(record.total_ends / beams)
            else:
                record.number_of_beams = record.number_of_beams or 0
                record.ends_per_beam = record.ends_per_beam or 0

            if not record.beam_length and record.planned_length > 0:
                record.beam_length = record.planned_length

    def _get_workcenter_max_capacity(self):
        """Return the minimum positive max_capacity across all assigned work centers."""
        self.ensure_one()
        capacities = [
            op.workcenter_id.max_capacity
            for op in self.operation_line_ids
            if op.workcenter_id and op.workcenter_id.max_capacity > 0
        ]
        return min(capacities) if capacities else 0.0

    def action_generate_beams(self):
        """Generate Warper Beam lines (by creel/beam count) and Production Batch lines (by work center max capacity)."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Beams / batches can only be generated while in Draft."))
            if record.total_ends <= 0:
                raise UserError(self.env._("Please add warp yarn lines with Ends > 0 before generating beams."))

            total_length = record.planned_length or record.beam_length
            batch_enabled = record._is_batch_assignment_enabled()
            max_cap = record._get_workcenter_max_capacity() if batch_enabled else 0.0
            cap_batches = (
                math.ceil(total_length / max_cap)
                if batch_enabled and max_cap > 0 and total_length > max_cap
                else 0
            )

            beam_count = record.number_of_beams
            if beam_count <= 0 and record.creel_capacity > 0:
                beam_count = math.ceil(record.total_ends / record.creel_capacity)

            if beam_count <= 0 and cap_batches <= 0:
                raise UserError(self.env._(
                    "Please set Work Center Max Capacity, Creel Capacity, or Number of Beams greater than zero."
                ))

            commands = [fields.Command.clear()]
            seq = 10
            default_length = record.beam_length or record.planned_length

            if beam_count > 0:
                base_ends, remainder = divmod(record.total_ends, beam_count)
                for idx in range(beam_count):
                    ends = base_ends + (1 if idx < remainder else 0)
                    if record.creel_capacity > 0 and ends > record.creel_capacity:
                        raise UserError(self.env._(
                            "Beam %(beam)s has %(ends)s ends, which exceeds Creel Capacity (%(cap)s).",
                            beam=idx + 1,
                            ends=ends,
                            cap=record.creel_capacity,
                        ))
                    commands.append(fields.Command.create({
                        'sequence': seq,
                        'line_type': 'beam',
                        'beam_no': self.env._('Beam %s', idx + 1),
                        'ends': ends,
                        'beam_length': default_length,
                        'creel_capacity': record.creel_capacity,
                        'section_count': 1,
                    }))
                    seq += 10

            if cap_batches > 1:
                remaining_length = total_length
                for idx in range(cap_batches):
                    batch_len = round(min(remaining_length, max_cap), 2)
                    remaining_length = max(0.0, remaining_length - batch_len)
                    commands.append(fields.Command.create({
                        'sequence': seq,
                        'line_type': 'batch',
                        'beam_no': self.env._('Batch %s', idx + 1),
                        'ends': record.total_ends,
                        'beam_length': batch_len,
                        'creel_capacity': record.creel_capacity,
                        'section_count': 1,
                    }))
                    seq += 10

            vals = {'beam_line_ids': commands}
            if beam_count > 0:
                vals['number_of_beams'] = beam_count
                vals['ends_per_beam'] = math.ceil(record.total_ends / beam_count)
                vals['beam_length'] = default_length
            record.write(vals)

    def action_schedule_stages(self):
        """Chain Planned Start / Planned End across operation lines in sequence order."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Stages can only be scheduled while in Draft."))
            ops = record.operation_line_ids.sorted(key=lambda r: (r.sequence, r.id))
            if not ops:
                continue
            current_start = ops[0].date_start or (
                fields.Datetime.to_datetime(record.planning_date)
                if record.planning_date
                else fields.Datetime.now()
            )
            for op in ops:
                start = op.date_start if op == ops[0] and op.date_start else current_start
                duration_mins = op.duration_expected if op.duration_expected > 0 else 60.0
                end = start + timedelta(minutes=duration_mins)
                op.write({
                    'date_start': start,
                    'date_finished': end,
                })
                current_start = end

    @api.onchange('fabric_id')
    def _onchange_fabric_id(self):
        self.fabric_type_id = self.fabric_id.fabric_type_id if self.fabric_id else False
        self._sync_operation_workcenters(raise_on_mismatch=False)

    @api.onchange('fabric_type_id')
    def _onchange_fabric_type_id(self):
        self._sync_operation_workcenters(raise_on_mismatch=False)

    def _sync_operation_workcenters(self, raise_on_mismatch=True):
        for record in self:
            for op_line in record.operation_line_ids:
                if op_line.operation_id:
                    workcenter = record._get_workcenter_for_operation(
                        op_line.operation_id, raise_on_mismatch=raise_on_mismatch
                    )
                    if workcenter:
                        op_line.workcenter_id = workcenter

    @api.depends('line_ids.ends')
    def _compute_total_ends(self):
        for record in self:
            record.total_ends = sum(record.line_ids.mapped('ends'))

    @api.depends('line_ids.required_quantity', 'weft_line_ids.required_quantity')
    def _compute_yarn_totals(self):
        for record in self:
            record.total_warp_qty = sum(record.line_ids.mapped('required_quantity'))
            record.total_weft_qty = sum(record.weft_line_ids.mapped('required_quantity'))

    @api.onchange(
        'planned_length',
        'planned_length_uom_id',
        'ppi',
        'fabric_width',
        'fabric_width_uom',
    )
    def _onchange_yarn_calc_params(self):
        self.line_ids._compute_required_quantity()
        self.weft_line_ids._compute_required_quantity()
        self._compute_yarn_totals()

    def _get_planned_length_meters(self):
        self.ensure_one()
        if self.planned_length <= 0:
            return 0.0
        meter_uom = self.env.ref('uom.product_uom_meter', raise_if_not_found=False)
        if meter_uom and self.planned_length_uom_id and self.planned_length_uom_id != meter_uom:
            try:
                return self.planned_length_uom_id._compute_quantity(
                    self.planned_length, meter_uom, raise_if_failure=True
                )
            except UserError:
                return self.planned_length
        return self.planned_length

    def _get_fabric_width_inches(self):
        self.ensure_one()
        if self.fabric_width <= 0:
            return 0.0
        if self.fabric_width_uom == 'cm':
            return self.fabric_width / 2.54
        return self.fabric_width

    @api.model
    def _is_weight_uom(self, uom):
        if not uom:
            return False
        weight_uoms = self.env['uom.uom']
        for xml_id in (
            'uom.product_uom_kgm',
            'uom.product_uom_gram',
            'uom.product_uom_ton',
            'uom.product_uom_lb',
            'uom.product_uom_oz',
        ):
            rec = self.env.ref(xml_id, raise_if_not_found=False)
            if rec:
                weight_uoms |= rec
        unit_uom = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        current = uom
        visited = set()
        while current and current.id not in visited:
            if current in weight_uoms:
                return True
            if unit_uom and current == unit_uom:
                return False
            visited.add(current.id)
            current = getattr(current, 'relative_uom_id', False)
        return False

    @api.model
    def _compute_yarn_weight(
        self, total_length_m, yarn_count, count_unit, waste_percent=0.0, target_uom=False
    ):
        """Convert total yarn length in meters and yarn count into target UoM weight."""
        if total_length_m <= 0 or yarn_count <= 0:
            return 0.0
        unit = count_unit or 'ne'
        if unit == 'ne':
            weight_kg = total_length_m / (1693.36 * yarn_count)
        elif unit == 'tex':
            weight_kg = (total_length_m * yarn_count) / 1000000.0
        elif unit == 'denier':
            weight_kg = (total_length_m * yarn_count) / 9000000.0
        else:
            return 0.0

        weight_kg *= 1.0 + (waste_percent or 0.0) / 100.0
        if target_uom and self._is_weight_uom(target_uom):
            kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
            if kg_uom and target_uom != kg_uom:
                try:
                    converted = kg_uom._compute_quantity(
                        weight_kg, target_uom, raise_if_failure=True
                    )
                    return target_uom.round(converted)
                except UserError as err:
                    _logger.debug(
                        "Weight UoM conversion to '%s' failed; using kg value: %s",
                        target_uom.display_name,
                        err,
                    )
            return target_uom.round(weight_kg)
        return round(weight_kg, 2)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.production.planning'
                ) or 'New'
            if vals.get('fabric_id') and not vals.get('fabric_type_id'):
                fabric = self.env['product.product'].browse(vals['fabric_id'])
                if fabric.fabric_type_id:
                    vals['fabric_type_id'] = fabric.fabric_type_id.id

        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            if record.fabric_type_id and 'operation_line_ids' not in vals:
                record._sync_operation_workcenters(raise_on_mismatch=False)
        return records

    def write(self, vals):
        if vals.get('fabric_id') and 'fabric_type_id' not in vals:
            fabric = self.env['product.product'].browse(vals['fabric_id'])
            vals = dict(vals, fabric_type_id=fabric.fabric_type_id.id or False)
        elif 'fabric_id' in vals and not vals['fabric_id'] and 'fabric_type_id' not in vals:
            vals = dict(vals, fabric_type_id=False)
        res = super().write(vals)
        if 'fabric_type_id' in vals and 'operation_line_ids' not in vals:
            self.filtered(lambda r: r.state == 'draft')._sync_operation_workcenters(
                raise_on_mismatch=False
            )
        return res

    def action_confirm(self):
        self.ensure_one()

        # If MO already exists, open it instead of creating another one
        if self.production_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Weaving Order',
                'res_model': 'mrp.production',
                'view_mode': 'form',
                'res_id': self.production_id.id,
                'target': 'current',
            }

        if not self.fabric_id:
            raise UserError(self.env._("Please select a fabric."))

        if self.planned_length <= 0:
            raise UserError(self.env._("Planned length must be greater than zero."))

        if not self.line_ids:
            raise UserError(self.env._("Please add at least one yarn line."))

        for line in self.line_ids:
            if line.ends <= 0:
                raise UserError(
                    self.env._(
                        "Ends must be greater than zero for yarn '%s'.",
                        line.yarn_id.display_name,
                    )
                )
            if line.required_quantity <= 0:
                raise UserError(
                    self.env._(
                        "Required quantity must be greater than zero for yarn '%s'.",
                        line.yarn_id.display_name,
                    )
                )

        for weft_line in self.weft_line_ids:
            if weft_line.required_quantity <= 0:
                raise UserError(
                    self.env._(
                        "Required quantity must be greater than zero for weft yarn '%s'.",
                        weft_line.yarn_id.display_name,
                    )
                )

        for sizing_line in self.sizing_line_ids:
            if sizing_line.required_quantity <= 0:
                raise UserError(
                    self.env._(
                        "Required quantity must be greater than zero for sizing material '%s'.",
                        sizing_line.product_id.display_name,
                    )
                )

        if self.env['textile.material.requisition']._is_material_requisition_enabled():
            approved_reqs = self.requisition_ids.filtered(
                lambda r: r.state in ('approved', 'issued')
            )
            if not approved_reqs:
                raise UserError(self.env._(
                    "Material Requisition Slips are enabled. Please create and approve "
                    "(or issue) a Material Requisition Slip before confirming '%s'.",
                    self.name,
                ))

        if self._is_create_mo_on_receipt_enabled():
            # Check yarn availability before creating MO when receipt-gated flow is enabled
            shortages = self._get_yarn_shortages()

            if shortages:
                active_purchases = self.purchase_ids.filtered(
                    lambda po: po.state != 'cancel'
                )
                uncovered_shortages = self._get_uncovered_shortages(
                    shortages, active_purchases
                )

                if uncovered_shortages:
                    purchase_orders = self._create_shortage_purchase_orders(
                        uncovered_shortages
                    )
                    active_purchases |= purchase_orders

                if self.state == 'draft':
                    self.state = 'waiting_material'

                return self._action_open_purchase_orders(active_purchases)

        self._create_manufacturing_order()
        return self.action_view_production()

    def _action_open_purchase_orders(self, purchase_orders):
        self.ensure_one()
        if len(purchase_orders) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Purchase Order',
                'res_model': 'purchase.order',
                'view_mode': 'form',
                'res_id': purchase_orders.id,
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Orders',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', purchase_orders.ids)],
            'target': 'current',
        }

    def _create_single_manufacturing_order(
        self, product_qty, origin_label, required_by_product, workorder_commands
    ):
        """Create, confirm, reserve, and plan a single mrp.production record."""
        self.ensure_one()
        production_create_vals = {
            'product_id': self.fabric_id.id,
            'product_qty': product_qty,
            'production_planning_id': self.id,
            'origin': origin_label,
            'company_id': (self.company_id or self.env.company).id,
        }
        scheduled_starts = [
            op.date_start for op in self.operation_line_ids if op.date_start
        ]
        if scheduled_starts:
            production_create_vals['date_start'] = min(scheduled_starts)
        elif self.planning_date:
            production_create_vals['date_start'] = fields.Datetime.to_datetime(
                self.planning_date
            )
        if self.planned_length_uom_id:
            production_create_vals['product_uom_id'] = self.planned_length_uom_id.id

        if self.env['textile.material.requisition']._is_material_requisition_enabled():
            issued_req = self.requisition_ids.filtered(
                lambda r: r.state in ('approved', 'issued')
                and r.dest_location_id.usage == 'internal'
                and any(line.issued_qty > 0 for line in r.line_ids)
            )[:1]
            if issued_req:
                production_create_vals['location_src_id'] = issued_req.dest_location_id.id

        production = self.env['mrp.production'].create(production_create_vals)

        component_moves = []
        for product, required_qty in required_by_product.items():
            if required_qty <= 0:
                continue
            move_vals = production._get_move_raw_values(
                product,
                required_qty,
                product.uom_id,
            )
            component_moves.append(fields.Command.create(move_vals))

        production_vals = {}
        if component_moves:
            production_vals['move_raw_ids'] = [fields.Command.clear()] + component_moves
        if workorder_commands:
            production_vals['workorder_ids'] = [fields.Command.clear()] + workorder_commands
        if production_vals:
            production.write(production_vals)

        production.action_confirm()
        production.action_assign()
        production.button_plan()
        return production

    def _create_manufacturing_order(self):
        self.ensure_one()

        if self.production_id:
            return self.production_id

        if not self.fabric_id:
            raise UserError(self.env._("Please select a fabric."))

        if self.planned_length <= 0:
            raise UserError(self.env._("Planned length must be greater than zero."))

        if self.planned_length_uom_id:
            try:
                self.planned_length_uom_id._compute_quantity(
                    1.0, self.fabric_id.uom_id, raise_if_failure=True
                )
            except UserError:
                raise UserError(self.env._(
                    "Length UoM '%(plan_uom)s' is incompatible with Fabric UoM '%(fabric_uom)s'.",
                    plan_uom=self.planned_length_uom_id.display_name,
                    fabric_uom=self.fabric_id.uom_id.display_name,
                ))

        workorder_commands = self._prepare_workorder_commands()
        total_required = self._get_required_yarn_quantities()

        batch_lines = (
            self.beam_line_ids.filtered(
                lambda b: b.line_type == 'batch' and b.beam_length > 0
            ).sorted(key=lambda b: (b.sequence, b.id))
            if self._is_batch_assignment_enabled()
            else self.env['textile.production.planning.beam']
        )
        created_productions = self.env['mrp.production']
        if len(batch_lines) > 1:
            total_batch_len = sum(batch_lines.mapped('beam_length'))
            remaining_by_product = dict(total_required)
            for idx, batch in enumerate(batch_lines):
                if idx == len(batch_lines) - 1:
                    batch_materials = remaining_by_product
                else:
                    ratio = batch.beam_length / total_batch_len
                    batch_materials = {}
                    for product, total_qty in total_required.items():
                        qty = product.uom_id.round(total_qty * ratio)
                        batch_materials[product] = qty
                        remaining_by_product[product] = max(
                            0.0, remaining_by_product[product] - qty
                        )
                created_productions |= self._create_single_manufacturing_order(
                    batch.beam_length,
                    f"{self.name} ({batch.beam_no})",
                    batch_materials,
                    workorder_commands,
                )
        else:
            created_productions |= self._create_single_manufacturing_order(
                self.planned_length,
                self.name,
                total_required,
                workorder_commands,
            )

        primary_production = created_productions[:1]
        self.write({
            'production_id': primary_production.id,
            'state': 'confirmed',
        })

        return primary_production

    def _prepare_workorder_commands(self):
        self.ensure_one()
        if not self.operation_line_ids:
            return self._prepare_default_workorder_commands()

        workorder_commands = []
        wo_fields = self.env['mrp.workorder']._fields
        for op_line in self.operation_line_ids.sorted(key=lambda r: (r.sequence, r.id)):
            workcenter = op_line.workcenter_id
            if op_line.operation_id:
                default_wc = op_line.operation_id.workcenter_id
                if not workcenter or (
                    self.fabric_type_id
                    and default_wc
                    and workcenter == default_wc
                    and default_wc.fabric_type_id != self.fabric_type_id
                ):
                    workcenter = self._get_workcenter_for_operation(
                        op_line.operation_id,
                        date_start=op_line.date_start,
                        date_finished=op_line.date_finished,
                    )
            if not workcenter:
                raise UserError(
                    self.env._(
                        "No work center configured for operation '%s'.",
                        op_line.name,
                    )
                )
            vals = {
                'name': op_line.name,
                'workcenter_id': workcenter.id,
                'sequence': op_line.sequence,
                'duration_expected': op_line.duration_expected,
            }
            if op_line.operation_id:
                vals['operation_id'] = op_line.operation_id.id
            if op_line.date_start and 'date_start' in wo_fields:
                vals['date_start'] = op_line.date_start
            if op_line.date_finished and 'date_finished' in wo_fields:
                vals['date_finished'] = op_line.date_finished
            workorder_commands.append(fields.Command.create(vals))
        return workorder_commands

    def _prepare_default_workorder_commands(self):
        self.ensure_one()
        workorder_commands = []
        for xml_id in WEAVING_OPERATION_XML_IDS:
            operation = self.env.ref(xml_id, raise_if_not_found=False)
            if not operation:
                raise UserError(
                    self.env._(
                        "Default operation '%s' was not found. Please upgrade the Textile Weaving module.",
                        xml_id,
                    )
                )
            workcenter = self._get_workcenter_for_operation(operation)
            workorder_commands.append(fields.Command.create({
                'name': operation.name,
                'workcenter_id': workcenter.id,
                'operation_id': operation.id,
                'sequence': operation.sequence,
                'duration_expected': operation.time_cycle,
            }))
        return workorder_commands

    def _pick_best_workcenter(self, candidates, date_start=False, date_finished=False):
        """Filter candidates by machine status and schedule conflicts."""
        if not candidates:
            return self.env['mrp.workcenter']

        unblocked = candidates.filtered(
            lambda wc: getattr(wc, 'working_state', 'normal') != 'blocked'
        )
        if unblocked:
            candidates = unblocked

        if date_start and date_finished:
            Workorder = self.env['mrp.workorder']
            free_wcs = candidates.filtered(
                lambda wc: not Workorder.search_count([
                    ('workcenter_id', '=', wc.id),
                    ('state', 'not in', ('done', 'cancel')),
                    ('date_start', '<', date_finished),
                    ('date_finished', '>', date_start),
                ])
            )
            if free_wcs:
                return free_wcs[0]

        return candidates[0]

    def _get_workcenter_for_operation(
        self, operation, raise_on_mismatch=True, date_start=False, date_finished=False
    ):
        self.ensure_one()
        default_wc = operation.workcenter_id
        if not default_wc:
            if raise_on_mismatch:
                raise UserError(
                    self.env._(
                        "No work center configured on operation '%s'.",
                        operation.name,
                    )
                )
            return self.env['mrp.workcenter']

        fabric_type = self.fabric_type_id
        if not fabric_type:
            return default_wc

        company = self.company_id or self.env.company
        if default_wc.fabric_type_id == fabric_type and (
            not default_wc.company_id or default_wc.company_id == company
        ):
            picked = self._pick_best_workcenter(
                default_wc, date_start=date_start, date_finished=date_finished
            )
            if picked:
                return picked

        alt_wcs = default_wc.alternative_workcenter_ids.filtered(
            lambda wc: wc.active
            and wc.fabric_type_id == fabric_type
            and (not wc.company_id or wc.company_id == company)
        )
        if alt_wcs:
            return self._pick_best_workcenter(
                alt_wcs, date_start=date_start, date_finished=date_finished
            )

        fabric_wcs = self.env['mrp.workcenter'].search([
            ('fabric_type_id', '=', fabric_type.id),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
        ])
        if fabric_wcs:
            op_keywords = self._get_operation_keywords(operation, default_wc)
            matched_wcs = fabric_wcs.filtered(
                lambda wc: self._workcenter_matches_keywords(wc, op_keywords)
            )
            if matched_wcs:
                return self._pick_best_workcenter(
                    matched_wcs, date_start=date_start, date_finished=date_finished
                )

            weaving_op = self.env.ref(
                'textile_weaving.operation_weaving', raise_if_not_found=False
            )
            if weaving_op and operation == weaving_op:
                other_keywords = self._get_other_operation_keywords(operation)
                general_wcs = fabric_wcs.filtered(
                    lambda wc: not self._workcenter_matches_keywords(wc, other_keywords)
                )
                if general_wcs:
                    return self._pick_best_workcenter(
                        general_wcs, date_start=date_start, date_finished=date_finished
                    )

        if default_wc.fabric_type_id and default_wc.fabric_type_id != fabric_type:
            if raise_on_mismatch:
                raise UserError(
                    self.env._(
                        "No work center is configured for operation '%(op)s' and fabric type '%(fabric)s'.",
                        op=operation.name,
                        fabric=fabric_type.display_name,
                    )
                )
            return self.env['mrp.workcenter']

        return default_wc

    def _get_operation_keywords(self, operation, workcenter=None):
        keywords = set()
        for value in (
            operation.name,
            workcenter.name if workcenter else False,
            workcenter.code if workcenter else False,
        ):
            if value:
                keywords.add(value.strip().lower())

        op_xml_id_keywords = {
            'textile_weaving.operation_warping': ('warp',),
            'textile_weaving.operation_sizing': ('sizing', 'size'),
            'textile_weaving.operation_weaving': ('weav', 'loom'),
        }
        for xml_id, stems in op_xml_id_keywords.items():
            ref_op = self.env.ref(xml_id, raise_if_not_found=False)
            if ref_op and ref_op == operation:
                keywords.update(stems)
        return keywords

    def _get_other_operation_keywords(self, operation):
        keywords = set()
        for xml_id in WEAVING_OPERATION_XML_IDS:
            other_op = self.env.ref(xml_id, raise_if_not_found=False)
            if other_op and other_op != operation:
                keywords.update(
                    self._get_operation_keywords(other_op, other_op.workcenter_id)
                )
        return keywords

    @staticmethod
    def _workcenter_matches_keywords(workcenter, keywords):
        haystack = f"{workcenter.name or ''} {workcenter.code or ''}".lower()
        return any(kw and kw in haystack for kw in keywords)

    def action_done(self):
        for record in self:
            pending_mos = (record.production_ids | record.production_id).filtered(
                lambda m: m.state not in ('done', 'cancel')
            )
            if pending_mos:
                raise UserError(self.env._(
                    "Cannot mark production plan '%(plan)s' as done until Weaving Order '%(mo)s' is completed.",
                    plan=record.name,
                    mo=pending_mos[0].name,
                ))
            record.state = 'done'

    def action_cancel(self):
        for record in self:
            if record.state == 'done':
                raise UserError(self.env._("You cannot cancel a completed production plan."))
            mos = record.production_ids | record.production_id
            done_mo = mos.filtered(lambda m: m.state == 'done')
            if done_mo:
                raise UserError(self.env._(
                    "Cannot cancel production plan '%(plan)s' because Weaving Order '%(mo)s' is already done.",
                    plan=record.name,
                    mo=done_mo[0].name,
                ))
            active_mos = mos.filtered(lambda m: m.state != 'cancel')
            if active_mos:
                active_mos.with_context(
                    skip_production_planning_cancel=True
                ).action_cancel()
            active_pos = record.purchase_ids.filtered(
                lambda po: po.state not in ('cancel', 'done')
            )
            if active_pos:
                active_pos.button_cancel()
            record.state = 'cancelled'

    def action_reset_to_draft(self):
        for record in self:
            mos = record.production_ids | record.production_id
            active_mo = mos.filtered(lambda m: m.state != 'cancel')
            if active_mo:
                raise UserError(self.env._(
                    "Cannot reset production plan '%(plan)s' to draft while Weaving Order '%(mo)s' is active.",
                    plan=record.name,
                    mo=active_mo[0].name,
                ))
            vals = {'state': 'draft'}
            if record.production_id and record.production_id.state == 'cancel':
                vals['production_id'] = False
            record.write(vals)

    def _compute_production_count(self):
        for record in self:
            mos = record.production_ids | record.production_id
            record.production_count = len(mos)

    def action_view_production(self):
        self.ensure_one()
        mos = self.production_ids | self.production_id
        if not mos:
            return
        if len(mos) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Weaving Order',
                'res_model': 'mrp.production',
                'view_mode': 'form',
                'res_id': mos.id,
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Weaving Orders',
            'res_model': 'mrp.production',
            'view_mode': 'list,form',
            'domain': [('id', 'in', mos.ids)],
            'target': 'current',
        }

    def _compute_use_material_requisition(self):
        enabled = self.env['textile.material.requisition']._is_material_requisition_enabled()
        for record in self:
            record.use_material_requisition = enabled

    def _compute_requisition_count(self):
        for record in self:
            record.requisition_count = len(record.requisition_ids)

    def action_create_material_requisition(self):
        self.ensure_one()
        Requisition = self.env['textile.material.requisition']
        Requisition._check_feature_enabled()
        required = self._get_required_yarn_quantities()
        if not required:
            raise UserError(self.env._("No yarn or sizing material quantities found on this plan."))
        line_commands = [
            fields.Command.create({
                'product_id': product.id,
                'description': product.display_name,
                'requested_qty': qty,
            })
            for product, qty in required.items()
        ]
        req = Requisition.create({
            'required_date': self.planning_date,
            'company_id': (self.company_id or self.env.company).id,
            'production_planning_id': self.id,
            'production_id': self.production_id.id if self.production_id else False,
            'line_ids': line_commands,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Material Requisition Slip'),
            'res_model': 'textile.material.requisition',
            'view_mode': 'form',
            'res_id': req.id,
            'target': 'current',
        }

    def action_view_material_requisitions(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Material Requisitions'),
            'res_model': 'textile.material.requisition',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.requisition_ids.ids)],
        }
        if len(self.requisition_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.requisition_ids.id
        return action

    @api.model
    def _is_batch_assignment_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_knitting.enable_batch_assignment')], limit=1)
        )
        return str(param.value).lower() in ('true', '1') if param else False

    def _compute_is_batch_assignment_enabled(self):
        enabled = self._is_batch_assignment_enabled()
        for record in self:
            record.is_batch_assignment_enabled = enabled

    @api.model
    def _is_create_mo_on_receipt_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_base.create_mo_on_receipt')], limit=1)
        )
        return str(param.value).lower() in ('true', '1') if param else False

    def _get_mrp_source_location(self, company):
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            '|',
            ('company_id', '=', company.id),
            ('company_id', '=', False),
        ], limit=1)
        if picking_type:
            return (
                picking_type.default_location_src_id
                or picking_type.warehouse_id.lot_stock_id
            )
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', company.id),
        ], limit=1)
        return warehouse.lot_stock_id if warehouse else False

    def _get_required_yarn_quantities(self):
        """Return total required quantity per yarn product across warp and weft lines."""
        self.ensure_one()
        required_by_yarn = {}
        for line in self.line_ids:
            product = line.yarn_id
            if not product or line.required_quantity <= 0:
                continue
            required_by_yarn[product] = (
                required_by_yarn.get(product, 0.0) + line.required_quantity
            )
        for weft_line in self.weft_line_ids:
            product = weft_line.yarn_id
            if not product or weft_line.required_quantity <= 0:
                continue
            required_by_yarn[product] = (
                required_by_yarn.get(product, 0.0) + weft_line.required_quantity
            )
        for sizing_line in self.sizing_line_ids:
            product = sizing_line.product_id
            if not product or sizing_line.required_quantity <= 0:
                continue
            required_by_yarn[product] = (
                required_by_yarn.get(product, 0.0) + sizing_line.required_quantity
            )
        return required_by_yarn

    def _get_yarn_shortages(self, extra_locations=None):
        company = self.company_id or self.env.company
        src_location = self._get_mrp_source_location(company)
        check_locations = self.env['stock.location']
        if src_location:
            check_locations |= src_location
        if extra_locations:
            check_locations |= extra_locations
        required_by_yarn = self._get_required_yarn_quantities()

        self.env['stock.move'].flush_model()
        self.env['stock.move.line'].flush_model()
        self.env['stock.quant'].flush_model()
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        shortages = []
        for product, required_qty in required_by_yarn.items():
            is_storable = (
                product.is_storable
                if 'is_storable' in product._fields
                else product.type == 'product'
            )
            if is_storable:
                available_qty = 0.0
                locations_to_check = check_locations or [False]
                for loc in locations_to_check:
                    prod_ctx = product.with_company(company)
                    if loc:
                        prod_ctx = prod_ctx.with_context(location=loc.id)
                    prod_ctx.invalidate_recordset([
                        'qty_available',
                        'virtual_available',
                        'free_qty',
                        'incoming_qty',
                        'outgoing_qty',
                    ])
                    available_qty += prod_ctx.free_qty
            else:
                received_lines = (
                    self.purchase_ids.filtered(lambda po: po.state != 'cancel')
                    .mapped('order_line')
                    .filtered(lambda line: line.product_id == product)
                )
                available_qty = 0.0
                for po_line in received_lines:
                    if po_line.qty_received <= 0:
                        continue
                    line_uom = (
                        (po_line[po_uom_field] if po_uom_field else False)
                        or product.uom_id
                    )
                    available_qty += line_uom._compute_quantity(
                        po_line.qty_received, product.uom_id
                    )

            issued_by_req = 0.0
            if self.env['textile.material.requisition']._is_material_requisition_enabled():
                req_lines = self.requisition_ids.filtered(
                    lambda r: r.state in ('approved', 'issued')
                ).mapped('line_ids').filtered(lambda line: line.product_id == product)
                for req_line in req_lines:
                    if req_line.issued_qty > 0:
                        req_uom = req_line.uom_id or product.uom_id
                        issued_by_req += req_uom._compute_quantity(
                            req_line.issued_qty, product.uom_id
                        )

            shortage_qty = required_qty - (available_qty + issued_by_req)
            if product.uom_id.compare(shortage_qty, 0.0) > 0:
                shortages.append({
                    'product': product,
                    'quantity': shortage_qty,
                })

        return shortages

    def _get_uom_field_name(self, model_name):
        model_fields = self.env[model_name]._fields
        for field_name in ('uom_id', 'product_uom_id', 'product_uom'):
            if field_name in model_fields:
                return field_name
        return None

    def _get_uncovered_shortages(self, shortages, active_purchases):
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        ordered_by_yarn = {}
        for po_line in active_purchases.mapped('order_line'):
            product = po_line.product_id
            if not product or po_line.product_qty <= 0:
                continue
            line_uom = (po_line[po_uom_field] if po_uom_field else False) or product.uom_id
            qty_in_product_uom = line_uom._compute_quantity(
                po_line.product_qty, product.uom_id
            )
            ordered_by_yarn[product] = (
                ordered_by_yarn.get(product, 0.0) + qty_in_product_uom
            )

        uncovered = []
        for shortage in shortages:
            product = shortage['product']
            remaining_qty = shortage['quantity'] - ordered_by_yarn.get(product, 0.0)
            if product.uom_id.compare(remaining_qty, 0.0) > 0:
                uncovered.append({
                    'product': product,
                    'quantity': remaining_qty,
                })
        return uncovered

    def _create_shortage_purchase_orders(self, shortages):
        self.ensure_one()

        company = self.company_id or self.env.company
        seller_uom_field = self._get_uom_field_name('product.supplierinfo')
        po_uom_field = self._get_uom_field_name('purchase.order.line')
        # Group yarn shortages by vendor
        vendor_orders = {}

        for shortage in shortages:
            product = shortage['product']
            quantity = shortage['quantity']

            seller = product.seller_ids.filtered(
                lambda s: not s.company_id or s.company_id == company
            )[:1]

            if not seller:
                raise UserError(
                    self.env._("No vendor configured for yarn: %s", product.display_name)
                )

            vendor = seller.partner_id

            if vendor not in vendor_orders:
                vendor_orders[vendor] = []

            po_uom = (seller[seller_uom_field] if seller_uom_field else False) or product.uom_id
            po_qty = product.uom_id._compute_quantity(
                quantity, po_uom, rounding_method='UP'
            )
            vendor_orders[vendor].append({
                'product': product,
                'quantity': po_qty,
                'uom_id': po_uom.id,
                'price': seller.price,
            })

        purchase_orders = self.env['purchase.order']

        # Create one PO per vendor
        for vendor, lines in vendor_orders.items():

            order_lines = []

            for line in lines:
                product = line['product']

                line_vals = {
                    'product_id': product.id,
                    'name': product.display_name,
                    'product_qty': line['quantity'],
                    'price_unit': line['price'],
                }
                if po_uom_field:
                    line_vals[po_uom_field] = line['uom_id']
                order_lines.append(fields.Command.create(line_vals))

            po_vals = {
                'partner_id': vendor.id,
                'production_planning_id': self.id,
                'company_id': company.id,
                'order_line': order_lines,
            }
            if 'is_material_po' in self.env['purchase.order']._fields:
                po_vals['is_material_po'] = True
            if self.planning_date:
                po_vals['date_planned'] = fields.Datetime.to_datetime(
                    self.planning_date
                )

            purchase_order = self.env['purchase.order'].create(po_vals)

            purchase_orders |= purchase_order

        return purchase_orders

    def _compute_purchase_count(self):
        for record in self:
            record.purchase_count = len(record.purchase_ids)

    def action_view_purchase_orders(self):
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Orders',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('production_planning_id', '=', self.id)],
            'target': 'current',
        }


class TextileProductionPlanningLine(models.Model):
    _name = 'textile.production.planning.line'
    _description = 'Production Planning Line'

    planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        required=True,
        ondelete='cascade',
        help='Parent production planning record for this line.',
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Warp Yarn',
        required=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'yarn')],
        context={'default_is_material': True, 'default_material_type': 'yarn'},
        help='Warp yarn material required for this line.',
    )

    ends = fields.Integer(
        required=True,
        help='Number of warp ends allocated to this yarn.',
    )

    yarn_count = fields.Float(
        help='Numeric yarn count used to calculate required quantity.',
    )

    yarn_count_unit = fields.Selection([
        ('ne', 'Ne'),
        ('tex', 'Tex'),
        ('denier', 'Denier'),
    ], string='Count Unit', default='ne',
        help='Count system for the warp yarn (Ne, Tex, or Denier).')

    waste_percent = fields.Float(
        string='Waste %',
        default=0.0,
        help='Optional wastage percentage added to the calculated warp yarn quantity.',
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity',
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
        help='Required quantity of warp yarn in the yarn unit of measure.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='yarn_id.uom_id',
        readonly=True,
        help='Unit of measure of the selected warp yarn.',
    )

    remarks = fields.Char(
        help='Additional notes or remarks for this warp yarn line.',
    )

    @api.depends(
        'ends',
        'yarn_count',
        'yarn_count_unit',
        'waste_percent',
        'yarn_id',
        'yarn_id.uom_id',
        'planning_id.planned_length',
        'planning_id.planned_length_uom_id',
    )
    def _compute_required_quantity(self):
        for line in self:
            if line.yarn_count > 0 and line.ends > 0 and line.planning_id:
                length_m = line.planning_id._get_planned_length_meters()
                if length_m > 0:
                    line.required_quantity = line.planning_id._compute_yarn_weight(
                        line.ends * length_m,
                        line.yarn_count,
                        line.yarn_count_unit,
                        line.waste_percent,
                        line.uom_id,
                    )
                    continue
            line.required_quantity = line.required_quantity or 0.0


class TextileProductionPlanningOperation(models.Model):
    _name = 'textile.production.planning.operation'
    _description = 'Production Planning Operation'
    _order = 'sequence, id'

    planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        required=True,
        ondelete='cascade',
        help='Parent production planning record for this operation.',
    )

    sequence = fields.Integer(
        default=10,
        help='Execution order of the operation.',
    )

    operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        help='Optional template operation to copy name, duration, and work center from.',
    )

    name = fields.Char(
        string='Operation Name',
        required=True,
        help='Name of the operation created on the manufacturing order.',
    )

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        required=True,
        help='Work center assigned to execute this operation.',
    )

    duration_expected = fields.Float(
        string='Expected Duration',
        default=60.0,
        help='Expected operation duration in minutes.',
    )

    stage = fields.Selection([
        ('warping', 'Warping'),
        ('sizing', 'Sizing'),
        ('weaving', 'Weaving'),
        ('other', 'Other'),
    ], default='other',
        help='Production stage for scheduling (Warping, Sizing, or Weaving).')

    date_start = fields.Datetime(
        string='Planned Start',
        help='Planned start date and time for this stage.',
    )

    date_finished = fields.Datetime(
        string='Planned End',
        help='Planned end date and time for this stage.',
    )

    fabric_id = fields.Many2one(
        'product.product',
        related='planning_id.fabric_id',
        store=True,
        readonly=True,
    )

    state = fields.Selection(
        related='planning_id.state',
        string='Plan Status',
        store=True,
        readonly=True,
    )

    @api.onchange('date_start', 'duration_expected')
    def _onchange_schedule_dates(self):
        if self.date_start and self.duration_expected > 0:
            self.date_finished = self.date_start + timedelta(
                minutes=self.duration_expected
            )

    @api.onchange('operation_id')
    def _onchange_operation_id(self):
        if not self.operation_id:
            return
        self.name = self.operation_id.name
        self.stage = self.env['textile.production.planning']._get_stage_from_operation(
            self.operation_id
        )
        if self.operation_id.time_cycle or self.operation_id.time_cycle_manual:
            self.duration_expected = (
                self.operation_id.time_cycle or self.operation_id.time_cycle_manual
            )
        if self.planning_id:
            workcenter = self.planning_id._get_workcenter_for_operation(
                self.operation_id, raise_on_mismatch=False
            )
            if workcenter:
                self.workcenter_id = workcenter
                return
        if self.operation_id.workcenter_id:
            self.workcenter_id = self.operation_id.workcenter_id


class TextileProductionPlanningWeftLine(models.Model):
    _name = 'textile.production.planning.weft.line'
    _description = 'Production Planning Weft Line'

    planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        required=True,
        ondelete='cascade',
        help='Parent production planning record for this weft yarn line.',
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Weft Yarn',
        required=True,
        domain=[('is_material', '=', True), ('material_type', '=', 'yarn')],
        context={'default_is_material': True, 'default_material_type': 'yarn'},
        help='Weft yarn material for this line.',
    )

    yarn_count = fields.Float(
        help='Numeric yarn count used to calculate required weft quantity.',
    )

    yarn_count_unit = fields.Selection([
        ('ne', 'Ne'),
        ('tex', 'Tex'),
        ('denier', 'Denier'),
    ], string='Count Unit', default='ne',
        help='Count system for the weft yarn (Ne, Tex, or Denier).')

    weft_share_percent = fields.Float(
        string='Share %',
        default=100.0,
        help='Percentage of weft picks using this yarn.',
    )

    waste_percent = fields.Float(
        string='Waste %',
        default=0.0,
        help='Optional wastage percentage added to the calculated weft yarn quantity.',
    )

    required_quantity = fields.Float(
        string='Required Yarn Quantity',
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
        help='Required quantity of weft yarn in the yarn unit of measure.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='yarn_id.uom_id',
        readonly=True,
        help='Unit of measure of the selected weft yarn.',
    )

    remarks = fields.Char(
        help='Additional notes or remarks for this weft yarn line.',
    )

    @api.depends(
        'yarn_count',
        'yarn_count_unit',
        'weft_share_percent',
        'waste_percent',
        'yarn_id',
        'yarn_id.uom_id',
        'planning_id.planned_length',
        'planning_id.planned_length_uom_id',
        'planning_id.ppi',
        'planning_id.fabric_width',
        'planning_id.fabric_width_uom',
    )
    def _compute_required_quantity(self):
        for line in self:
            planning = line.planning_id
            if line.yarn_count > 0 and planning:
                length_m = planning._get_planned_length_meters()
                width_in = planning._get_fabric_width_inches()
                if length_m > 0 and width_in > 0 and planning.ppi > 0:
                    share = (line.weft_share_percent or 100.0) / 100.0
                    total_length_m = planning.ppi * width_in * length_m * share
                    line.required_quantity = planning._compute_yarn_weight(
                        total_length_m,
                        line.yarn_count,
                        line.yarn_count_unit,
                        line.waste_percent,
                        line.uom_id,
                    )
                    continue
            line.required_quantity = line.required_quantity or 0.0


class TextileProductionPlanningBeam(models.Model):
    _name = 'textile.production.planning.beam'
    _description = 'Production Planning Beam / Section'
    _order = 'sequence, id'

    planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        required=True,
        ondelete='cascade',
        help='Parent production planning record for this beam/section.',
    )

    sequence = fields.Integer(
        default=10,
        help='Order of the beam/section.',
    )

    line_type = fields.Selection([
        ('beam', 'Beam'),
        ('batch', 'Batch'),
    ], string='Type', default='beam', required=True,
        help='Beam: parallel warper beam splitting ends. Batch: length batch creating a separate MO.')

    beam_no = fields.Char(
        string='Beam / Section',
        required=True,
        help='Identifier for the warper beam or section.',
    )

    ends = fields.Integer(
        help='Number of warp ends allocated to this beam/section.',
    )

    beam_length = fields.Float(
        help='Warp length on this beam in the planning length unit.',
    )

    creel_capacity = fields.Integer(
        help='Creel capacity used for this beam/section.',
    )

    section_count = fields.Integer(
        string='Sections',
        default=1,
        help='Number of sections on this beam.',
    )

    remarks = fields.Char(
        help='Additional notes for this beam/section.',
    )


class TextileProductionPlanningSizingLine(models.Model):
    _name = 'textile.production.planning.sizing.line'
    _description = 'Production Planning Sizing Recipe Line'

    planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        required=True,
        ondelete='cascade',
        help='Parent production planning record for this sizing chemical line.',
    )

    product_id = fields.Many2one(
        'product.product',
        string='Sizing Material / Chemical',
        required=True,
        domain=[('is_material', '=', True)],
        context={'default_is_material': True, 'default_material_type': 'dyes_chemicals'},
        help='Sizing agent, starch, binder, or chemical used in sizing.',
    )

    recipe_percent = fields.Float(
        string='Recipe %',
        help='Share/percentage of sizing recipe or warp weight.',
    )

    required_quantity = fields.Float(
        compute='_compute_required_quantity',
        store=True,
        readonly=False,
        help='Required quantity of this sizing material to consume on the MO.',
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='product_id.uom_id',
        readonly=True,
        help='Unit of measure of the selected sizing material.',
    )

    remarks = fields.Char(
        help='Additional notes for this sizing chemical.',
    )

    @api.depends(
        'recipe_percent',
        'product_id',
        'product_id.uom_id',
        'planning_id.total_warp_qty',
        'planning_id.sizing_pickup_percent',
    )
    def _compute_required_quantity(self):
        for line in self:
            planning = line.planning_id
            if line.recipe_percent > 0 and planning and planning.total_warp_qty > 0:
                if planning.sizing_pickup_percent > 0:
                    qty = (
                        planning.total_warp_qty
                        * (planning.sizing_pickup_percent / 100.0)
                        * (line.recipe_percent / 100.0)
                    )
                else:
                    qty = planning.total_warp_qty * (line.recipe_percent / 100.0)
                line.required_quantity = (
                    line.uom_id.round(qty) if line.uom_id else round(qty, 2)
                )
            else:
                line.required_quantity = line.required_quantity or 0.0


