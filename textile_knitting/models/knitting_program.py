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
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round


class KnittingProgram(models.Model):
    _name = 'knitting.program'
    _description = 'Knitting Programme'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Programme Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: self.env._('New'),
    )
    date = fields.Date(
        string='Planned Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Greige Fabric',
        required=True,
        tracking=True,
        domain="[('material_type', '=', 'greige_fabric')]",
    )
    bom_id = fields.Many2one(
        'mrp.bom',
        string='Bill of Materials',
        domain=(
            "[('company_id', 'in', (False, company_id)), ('type', '=', 'normal'), "
            "'|', ('product_id', '=', product_id), '&', ('product_id', '=', False), "
            "('product_tmpl_id.product_variant_ids', '=', product_id)]"
        ),
        tracking=True,
        help='Optional BoM to auto-fill and scale yarn requirements by Planned Quantity.',
    )
    fabric_composition = fields.Char(
        string='Composition',
        related='product_id.material_composition',
        readonly=True,
    )
    fabric_spec = fields.Char(
        string='Material Specification',
        related='product_id.material_spec',
        readonly=True,
    )
    knit_structure_id = fields.Many2one(
        'knitting.knit.structure',
        tracking=True,
    )
    fabric_form = fields.Selection(
        selection=[
            ('tubular', 'Tubular'),
            ('open_width', 'Open Width'),
            ('piece', 'Piece / Trim'),
        ],
        default='tubular',
        tracking=True,
    )
    target_gsm = fields.Float(tracking=True)
    target_width = fields.Float(
        string='Target Width (in)',
        tracking=True,
        help='Flat tube width in inches for Tubular fabric, or full open width for Open Width fabric.',
    )
    planned_qty = fields.Float(
        string='Planned Quantity',
        required=True,
        tracking=True,
    )
    batch_qty = fields.Float(
        string='Batch Size',
        default=0.0,
        tracking=True,
        help='Maximum quantity per Knitting Order when splitting into batches (0 = single Knitting Order).',
    )
    is_batch_assignment_enabled = fields.Boolean(
        compute='_compute_is_batch_assignment_enabled',
    )
    remaining_qty = fields.Float(
        compute='_compute_remaining_qty',
        help='Unplanned quantity remaining to be split into Knitting Orders.',
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        required=True,
    )
    expected_wastage_pct = fields.Float(
        string='Expected Wastage (%)',
        default=0.0,
        tracking=True,
        help='Expected knitting wastage percentage added on top of theoretical net yarn weight.',
    )
    estimated_fabric_weight = fields.Float(
        string='Estimated Fabric Weight (kg)',
        compute='_compute_estimated_fabric_weight',
        store=True,
        help=(
            'Planned fabric weight in kg, converted directly for weight UoMs '
            'or computed from GSM and width for length UoMs.'
        ),
    )
    knitting_type = fields.Selection(
        selection=[
            ('weft', 'Weft Knitting'),
            ('warp', 'Warp Knitting'),
        ],
        required=True,
        tracking=True,
    )
    machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        domain="[('is_knitting_machine', '=', True), ('knitting_type', '=', knitting_type)]",
        tracking=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        string='Primary Operator',
        tracking=True,
    )
    rpm = fields.Float(string='Target RPM', tracking=True)
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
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
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('in_progress', 'In Progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    yarn_line_ids = fields.One2many(
        'knitting.program.line',
        'program_id',
        string='Yarn Requirements',
    )
    total_yarn_qty = fields.Float(
        string='Total Required Yarn',
        compute='_compute_total_yarn_qty',
        store=True,
    )
    notes = fields.Text()

    production_ids = fields.One2many(
        'mrp.production',
        'knitting_program_id',
        string='Knitting Orders',
    )
    production_count = fields.Integer(
        string='Knitting Orders Count',
        compute='_compute_production_count',
    )
    has_active_production = fields.Boolean(
        string='Has Active Knitting Order',
        compute='_compute_production_count',
    )
    is_material_requisition_enabled = fields.Boolean(
        compute='_compute_is_material_requisition_enabled',
    )
    requisition_ids = fields.One2many(
        'knitting.material.requisition',
        'program_id',
        string='Material Requisitions',
    )
    requisition_count = fields.Integer(
        string='Requisitions Count',
        compute='_compute_requisition_count',
    )
    has_active_requisition = fields.Boolean(
        string='Has Active Material Requisition',
        compute='_compute_requisition_count',
    )
    has_issued_requisition = fields.Boolean(
        compute='_compute_requisition_count',
    )
    produced_qty = fields.Float(
        string='Produced Quantity',
        compute='_compute_produced_qty',
    )

    has_yarn_shortage = fields.Boolean(
        compute='_compute_has_yarn_shortage',
    )
    uom_compatibility_warning = fields.Char(
        compute='_compute_uom_compatibility_warning',
    )
    is_receipt_gated_mo = fields.Boolean(
        string='Receipt-Gated MO Enabled',
        compute='_compute_is_receipt_gated_mo',
    )
    awaiting_po_receipt = fields.Boolean(
        string='Awaiting Yarn Receipt',
        compute='_compute_awaiting_po_receipt',
    )
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'knitting_program_id',
        string='Purchase Orders',
    )
    purchase_order_count = fields.Integer(
        compute='_compute_purchase_order_count',
    )

    @api.model
    def _is_create_mo_on_receipt_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param('textile_base.create_mo_on_receipt') == 'True'

    def _is_mto_enabled_for_product(self, product):
        """Return True if Replenish on Order (MTO) route is enabled on product or its category."""
        self.ensure_one()
        if not product:
            return False
        mto_route = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
        mto_routes = mto_route if mto_route else self.env['stock.route']
        warehouse_mto = self.env['stock.warehouse'].search([
            ('company_id', '=', self.company_id.id),
        ]).mapped('mto_pull_id.route_id')
        mto_routes |= warehouse_mto
        if not mto_routes:
            return False
        product_routes = product.route_ids | product.categ_id.total_route_ids
        return bool(product_routes & mto_routes)

    def _compute_is_receipt_gated_mo(self):
        enabled = self._is_create_mo_on_receipt_enabled()
        for rec in self:
            rec.is_receipt_gated_mo = enabled

    @api.depends('yarn_line_ids.shortage_qty')
    def _compute_has_yarn_shortage(self):
        for rec in self:
            rec.has_yarn_shortage = any(line.shortage_qty > 0 for line in rec.yarn_line_ids)

    @api.depends(
        'state',
        'has_active_production',
        'has_yarn_shortage',
        'purchase_order_ids.state',
        'purchase_order_ids.picking_ids.state',
    )
    def _compute_awaiting_po_receipt(self):
        receipt_gated = self._is_create_mo_on_receipt_enabled()
        for rec in self:
            if not receipt_gated or rec.state != 'confirmed' or rec.has_active_production:
                rec.awaiting_po_receipt = False
                continue
            open_pos = rec.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
            has_draft_po = any(po.state in ('draft', 'sent', 'to approve') for po in open_pos)
            has_pending_receipt = any(
                pk.picking_type_code == 'incoming' and pk.state not in ('done', 'cancel')
                for pk in open_pos.mapped('picking_ids')
            )
            if (
                open_pos
                and not has_draft_po
                and not has_pending_receipt
                and any(po.state in ('purchase', 'done') for po in open_pos)
            ):
                rec.awaiting_po_receipt = False
            else:
                rec.awaiting_po_receipt = bool(rec.has_yarn_shortage or has_draft_po or has_pending_receipt)

    @api.model
    def _is_material_requisition_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param('textile_base.enable_material_requisition') == 'True'

    def _compute_is_material_requisition_enabled(self):
        enabled = self._is_material_requisition_enabled()
        for rec in self:
            rec.is_material_requisition_enabled = enabled

    @api.depends('requisition_ids', 'requisition_ids.state')
    def _compute_requisition_count(self):
        for rec in self:
            rec.requisition_count = len(rec.requisition_ids)
            rec.has_active_requisition = any(r.state != 'cancelled' for r in rec.requisition_ids)
            rec.has_issued_requisition = any(r.state == 'issued' for r in rec.requisition_ids)

    def action_create_material_requisition(self):
        self.ensure_one()
        if not self._is_material_requisition_enabled():
            raise UserError(self.env._('Material Requisition Slips are disabled in Settings.'))
        if not self.yarn_line_ids:
            raise UserError(self.env._(
                'Please add at least one yarn requirement line before creating a Material Requisition Slip.'
            ))

        line_cmds = [
            fields.Command.create({
                'product_id': line.yarn_product_id.id,
                'requested_qty': line.required_qty or line.net_yarn_qty or 1.0,
                'uom_id': line.uom_id.id,
            })
            for line in self.yarn_line_ids
        ]
        requisition = self.env['knitting.material.requisition'].create({
            'program_id': self.id,
            'required_date': self.date,
            'company_id': self.company_id.id,
            'line_ids': line_cmds,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Material Requisition Slip'),
            'res_model': 'knitting.material.requisition',
            'view_mode': 'form',
            'res_id': requisition.id,
            'target': 'current',
        }

    def action_view_requisitions(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Material Requisition Slips'),
            'res_model': 'knitting.material.requisition',
            'domain': [('program_id', '=', self.id)],
            'context': {'default_program_id': self.id},
        }
        if len(self.requisition_ids) == 1:
            action.update({'view_mode': 'form', 'res_id': self.requisition_ids.id})
        else:
            action['view_mode'] = 'list,form'
        return action

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for rec in self:
            rec.purchase_order_count = len(rec.purchase_order_ids)

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Purchase Orders'),
            'res_model': 'purchase.order',
            'domain': [('knitting_program_id', '=', self.id)],
        }

        if len(self.purchase_order_ids) == 1:
            action.update({'view_mode': 'form', 'res_id': self.purchase_order_ids.id})
        else:
            action.update({'view_mode': 'list,form'})
        return action

    def _compute_fabric_weight_kg(self):
        """Return planned fabric weight in kilograms, or 0.0 when weight cannot be derived."""
        self.ensure_one()
        if self.planned_qty <= 0 or not self.uom_id:
            return 0.0

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if kg_uom and self.uom_id._has_common_reference(kg_uom):
            return self.uom_id._compute_quantity(self.planned_qty, kg_uom, round=False)

        meter_uom = self.env.ref('uom.product_uom_meter', raise_if_not_found=False)
        if (
            meter_uom
            and self.uom_id._has_common_reference(meter_uom)
            and self.target_gsm > 0
            and self.target_width > 0
            and self.fabric_form != 'piece'
        ):
            length_m = self.uom_id._compute_quantity(self.planned_qty, meter_uom, round=False)
            width_factor = 2.0 if self.fabric_form == 'tubular' else 1.0
            width_m = self.target_width * 0.0254 * width_factor
            return (length_m * width_m * self.target_gsm) / 1000.0

        return 0.0

    @api.depends('planned_qty', 'uom_id', 'target_gsm', 'target_width', 'fabric_form')
    def _compute_estimated_fabric_weight(self):
        for rec in self:
            rec.estimated_fabric_weight = round(rec._compute_fabric_weight_kg(), 4)

    @api.depends('yarn_line_ids.required_qty')
    def _compute_total_yarn_qty(self):
        for rec in self:
            rec.total_yarn_qty = sum(rec.yarn_line_ids.mapped('required_qty'))

    @api.depends('production_ids', 'production_ids.state')
    def _compute_production_count(self):
        for rec in self:
            rec.production_count = len(rec.production_ids)
            rec.has_active_production = any(p.state != 'cancel' for p in rec.production_ids)

    @api.depends('production_ids.state', 'production_ids.qty_produced')
    def _compute_produced_qty(self):
        for rec in self:
            done_mos = rec.production_ids.filtered(lambda p: p.state == 'done')
            rec.produced_qty = sum(done_mos.mapped('qty_produced'))

    @api.depends(
        'planned_qty', 'uom_id', 'target_gsm', 'target_width', 'fabric_form',
        'production_ids.state', 'production_ids.product_qty', 'production_ids.product_uom_id',
    )
    def _compute_remaining_qty(self):
        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        for rec in self:
            active_mos = rec.production_ids.filtered(lambda p: p.state != 'cancel')
            allocated = 0.0
            fabric_weight_kg = (
                rec._compute_fabric_weight_kg()
                if rec.uom_id and kg_uom and not rec.uom_id._has_common_reference(kg_uom)
                else 0.0
            )
            for mo in active_mos:
                if not rec.uom_id or not mo.product_uom_id or mo.product_uom_id == rec.uom_id:
                    allocated += mo.product_qty
                elif mo.product_uom_id._has_common_reference(rec.uom_id):
                    allocated += mo.product_uom_id._compute_quantity(mo.product_qty, rec.uom_id, round=False)
                elif kg_uom and mo.product_uom_id._has_common_reference(kg_uom) and fabric_weight_kg > 0:
                    mo_kg = mo.product_uom_id._compute_quantity(mo.product_qty, kg_uom, round=False)
                    allocated += rec.planned_qty * (mo_kg / fabric_weight_kg)
                else:
                    allocated += mo.product_qty
            rem = max(0.0, rec.planned_qty - allocated)
            rec.remaining_qty = rec.uom_id.round(rem) if rec.uom_id else round(rem, 4)

    def _get_machine_batch_capacity(self, machine):
        """Return machine batch capacity for the current fabric/UoM, falling back to max_capacity."""
        self.ensure_one()
        if not machine:
            return 0.0
        if self.product_id and self.uom_id:
            cap = machine._get_capacity(
                self.product_id,
                self.uom_id,
                default_capacity=machine.max_capacity,
            )[0]
            if cap > 0:
                return self.uom_id.round(cap)
        return machine.max_capacity

    def _get_free_knitting_machines(self, knitting_type, exclude_machine=None):
        """Return unoccupied knitting machines of knitting_type."""
        domain = [
            ('is_knitting_machine', '=', True),
            ('knitting_type', '=', knitting_type),
            ('active', '=', True),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ]
        if exclude_machine:
            domain.append(('id', '!=', exclude_machine.id))
        candidates = self.env['mrp.workcenter'].search(domain)
        if not candidates:
            return candidates

        busy_machines = self.env['mrp.production'].search([
            ('production_type', '=', 'knitting'),
            ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ('knitting_machine_id', 'in', candidates.ids),
        ]).mapped('knitting_machine_id')
        free = candidates - busy_machines
        if not free:
            return free

        return free.sorted(key=lambda wc: (0 if self._get_machine_batch_capacity(wc) > 0 else 1, wc.id))

    def _select_best_machine_for_qty(self, free_machines, target_qty):
        """Pick the free machine whose product/batch capacity best fits target_qty."""
        self.ensure_one()
        if not free_machines:
            return free_machines
        caps = {wc.id: self._get_machine_batch_capacity(wc) for wc in free_machines}
        with_cap = free_machines.filtered(lambda wc: caps[wc.id] > 0)
        if target_qty > 0 and with_cap:
            fitting = with_cap.filtered(lambda wc: caps[wc.id] >= target_qty)
            if fitting:
                return fitting.sorted(key=lambda wc: (caps[wc.id], wc.id))[:1]
            return with_cap.sorted(key=lambda wc: (-caps[wc.id], wc.id))[:1]
        return (with_cap or free_machines)[:1]

    @api.model
    def _is_batch_assignment_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param('textile_knitting.enable_batch_assignment') == 'True'

    def _compute_is_batch_assignment_enabled(self):
        enabled = self._is_batch_assignment_enabled()
        for rec in self:
            rec.is_batch_assignment_enabled = enabled

    def _plan_machine_batches(self, target_qty):
        """Return list of (batch_qty, machine) allocating primary machine then free compatible machines."""
        self.ensure_one()
        primary = self.machine_id
        if not self._is_batch_assignment_enabled() or self.batch_qty <= 0 or self.batch_qty >= target_qty:
            return [(target_qty, primary)]
        if target_qty / self.batch_qty > 200:
            raise UserError(self.env._('Batch size is too small and would generate more than 200 Knitting Orders.'))

        round_qty = (lambda q: self.uom_id.round(q)) if self.uom_id else (lambda q: round(q, 4))
        other_free = list(self._get_free_knitting_machines(
            self.knitting_type,
            exclude_machine=primary,
        ))

        plan = []
        rem = target_qty
        # First batch goes to the primary machine using batch_qty.
        first_qty = round_qty(min(self.batch_qty, rem))
        if first_qty > 0:
            plan.append((first_qty, primary))
            rem = round_qty(rem - first_qty)

        while rem > 1e-6:
            if len(plan) >= 200:
                raise UserError(self.env._('Batch size is too small and would generate more than 200 Knitting Orders.'))
            assigned_wc = other_free.pop(0) if other_free else primary
            wc_cap = self._get_machine_batch_capacity(assigned_wc) if assigned_wc else 0.0
            cap = wc_cap if wc_cap > 0 else self.batch_qty
            qty_i = round_qty(min(cap, rem))
            if qty_i <= 0:
                break
            plan.append((qty_i, assigned_wc))
            rem = round_qty(rem - qty_i)
        return plan or [(target_qty, primary)]

    def _create_knitting_order_record(self, via_receipt=False):
        """Create and link one or more batch Knitting Orders across available machines."""
        self.ensure_one()
        target_qty = self.remaining_qty
        if target_qty <= 0:
            return self.env['mrp.production']

        batch_plan = self._plan_machine_batches(target_qty)
        total_batches = len(batch_plan)
        ratio_total = (target_qty / self.planned_qty) if self.planned_qty > 0 else 1.0
        target_yarn_totals = {
            line.id: (
                line.uom_id.round(line.required_qty * ratio_total)
                if line.uom_id
                else round(line.required_qty * ratio_total, 4)
            )
            for line in self.yarn_line_ids
        }
        allocated_yarn = {line.id: 0.0 for line in self.yarn_line_ids}

        issued_req = self.requisition_ids.filtered(
            lambda r: r.state in ('approved', 'issued') and r.dest_location_id.usage == 'internal'
        )[:1]
        req_src_location = issued_req.dest_location_id if issued_req else False

        productions = self.env['mrp.production']
        for idx, (batch_qty_i, machine_i) in enumerate(batch_plan, start=1):
            move_raw_cmds = []
            for line in self.yarn_line_ids:
                if idx == total_batches:
                    yarn_qty = max(0.0, target_yarn_totals[line.id] - allocated_yarn[line.id])
                else:
                    raw_share = (
                        line.required_qty * (batch_qty_i / self.planned_qty)
                        if self.planned_qty > 0
                        else line.required_qty
                    )
                    yarn_qty = line.uom_id.round(raw_share) if line.uom_id else round(raw_share, 4)
                yarn_qty = line.uom_id.round(yarn_qty) if line.uom_id else round(yarn_qty, 4)
                allocated_yarn[line.id] += yarn_qty
                if yarn_qty > 0:
                    raw_vals = {
                        'product_id': line.yarn_product_id.id,
                        'product_uom_qty': yarn_qty,
                        'product_uom': line.uom_id.id,
                        'knitting_program_line_id': line.id,
                    }
                    if req_src_location:
                        raw_vals['location_id'] = req_src_location.id
                    move_raw_cmds.append(fields.Command.create(raw_vals))

            kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
            fabric_weight_kg = self._compute_fabric_weight_kg()
            if (
                kg_uom
                and self.uom_id
                and not self.uom_id._has_common_reference(kg_uom)
                and self.product_id.uom_id._has_common_reference(kg_uom)
                and fabric_weight_kg > 0
                and self.planned_qty > 0
            ):
                mo_uom = kg_uom
                mo_qty = kg_uom.round(fabric_weight_kg * (batch_qty_i / self.planned_qty))
            else:
                mo_uom = self.uom_id
                mo_qty = batch_qty_i

            origin = f'{self.name} (Batch {idx}/{total_batches})' if total_batches > 1 else self.name
            mo_vals = {
                'product_id': self.product_id.id,
                'bom_id': self.bom_id.id,
                'product_qty': mo_qty,
                'product_uom_id': mo_uom.id,
                'knitting_program_id': self.id,
                'knitting_type': self.knitting_type,
                'knitting_machine_id': machine_i.id if machine_i else False,
                'operator_id': self.operator_id.id,
                'rpm': self.rpm,
                'knit_structure_id': self.knit_structure_id.id,
                'fabric_form': self.fabric_form,
                'target_gsm': self.target_gsm,
                'target_width': self.target_width,
                'expected_wastage_pct': self.expected_wastage_pct,
                'production_type': 'knitting',
                'origin': origin,
                'move_raw_ids': move_raw_cmds,
            }
            if req_src_location:
                mo_vals['location_src_id'] = req_src_location.id
            productions |= self.env['mrp.production'].with_context(skip_compute_move_raw_ids=True).create(mo_vals)

        confirmed_pos = self.purchase_order_ids.filtered(
            lambda po: po.state in ('purchase', 'done') and not po.knitting_production_id
        )
        if confirmed_pos and productions:
            confirmed_pos.write({'knitting_production_id': productions[:1].id})
        if via_receipt and productions:
            mo_names = ', '.join(productions.mapped('name'))
            self.message_post(
                body=self.env._(
                    'Knitting Order(s) %(orders)s automatically created upon yarn receipt validation.',
                    orders=mo_names,
                )
            )
            for po in confirmed_pos:
                po.message_post(
                    body=self.env._('Knitting Order(s) %(orders)s created upon receipt validation.', orders=mo_names)
                )
        return productions

    def action_create_knitting_order(self):
        self.ensure_one()
        if self.state not in ('confirmed', 'in_progress'):
            raise UserError(self.env._(
                'Only confirmed or in-progress knitting programmes can generate Knitting Orders.'
            ))
        if self.remaining_qty <= 0:
            raise UserError(self.env._('No remaining quantity left to plan on this programme.'))
        if self._is_material_requisition_enabled() and not self.has_issued_requisition:
            raise UserError(self.env._(
                'Please issue the Material Requisition Slip before creating Knitting Orders.'
            ))
        if self._is_create_mo_on_receipt_enabled() and self.awaiting_po_receipt:
            raise UserError(self.env._(
                'Please validate the Purchase Order receipt(s) for the yarn shortage before creating Knitting Orders.'
            ))

        productions = self._create_knitting_order_record()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Knitting Orders'),
            'res_model': 'mrp.production',
            'domain': [('id', 'in', productions.ids)],
            'context': {'default_knitting_program_id': self.id, 'default_production_type': 'knitting'},
            'target': 'current',
        }
        if len(productions) == 1:
            action.update({
                'name': self.env._('Knitting Order'),
                'view_mode': 'form',
                'res_id': productions.id,
            })
        else:
            action['view_mode'] = 'list,form'
        return action

    def action_view_knitting_orders(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Knitting Orders'),
            'res_model': 'mrp.production',
            'domain': [('knitting_program_id', '=', self.id)],
            'context': {'default_knitting_program_id': self.id, 'default_production_type': 'knitting'},
        }
        if len(self.production_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.production_ids.id,
            })
        else:
            action['view_mode'] = 'list,form'
        return action

    def _populate_yarn_lines_from_bom(self):
        """Auto-fill yarn requirement lines from bom_id with mix % and expected wastage."""
        self.ensure_one()
        if not self.bom_id:
            return

        product = self.product_id or self.bom_id.product_id or self.bom_id.product_tmpl_id.product_variant_id
        if not product:
            return

        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        qty = self.planned_qty if self.planned_qty > 0 else self.bom_id.product_qty
        if self.uom_id and self.bom_id.product_uom_id:
            if self.uom_id._has_common_reference(self.bom_id.product_uom_id):
                qty = self.uom_id._compute_quantity(qty, self.bom_id.product_uom_id, round=False)
            elif kg_uom and self.bom_id.product_uom_id._has_common_reference(kg_uom):
                fabric_weight_kg = self._compute_fabric_weight_kg()
                if fabric_weight_kg > 0:
                    qty = kg_uom._compute_quantity(fabric_weight_kg, self.bom_id.product_uom_id, round=False)

        _boms, lines_done = self.bom_id.explode(product, qty)
        if not lines_done and self.bom_id.bom_line_ids:
            factor = qty / (self.bom_id.product_qty or 1.0)
            lines_done = [(line, {'qty': line.product_qty * factor}) for line in self.bom_id.bom_line_ids]

        raw_items = []
        total_weight_kg = 0.0
        for bom_line, line_data in lines_done:
            line_qty = line_data.get('qty', 0.0)
            if line_qty <= 0:
                continue
            line_kg = 0.0
            if kg_uom and bom_line.product_uom_id and bom_line.product_uom_id._has_common_reference(kg_uom):
                line_kg = bom_line.product_uom_id._compute_quantity(line_qty, kg_uom, round=False)
                total_weight_kg += line_kg
            raw_items.append((bom_line, line_qty, line_kg))

        if not raw_items:
            return

        wastage_factor = 1.0 + ((self.expected_wastage_pct or 0.0) / 100.0)
        total_raw_qty = sum(item[1] for item in raw_items)
        new_lines = []
        for bom_line, line_qty, line_kg in raw_items:
            if total_weight_kg > 0:
                yarn_pct = round((line_kg / total_weight_kg) * 100.0, 2)
            elif total_raw_qty > 0:
                yarn_pct = round((line_qty / total_raw_qty) * 100.0, 2)
            else:
                yarn_pct = 100.0
            gross_qty = (
                bom_line.product_uom_id.round(line_qty * wastage_factor)
                if bom_line.product_uom_id
                else float_round(line_qty * wastage_factor, precision_digits=4)
            )
            new_lines.append(fields.Command.create({
                'yarn_product_id': bom_line.product_id.id,
                'yarn_count': bom_line.product_id.material_spec,
                'yarn_pct': yarn_pct,
                'required_qty': gross_qty,
                'uom_id': bom_line.product_uom_id.id,
            }))

        self.yarn_line_ids = [fields.Command.clear()] + new_lines

    def _recompute_yarn_lines_from_specs(self):
        """Update line net and gross required quantities when fabric specs or wastage change."""
        self.ensure_one()
        fabric_weight_kg = self._compute_fabric_weight_kg()
        if fabric_weight_kg <= 0:
            return
        for line in self.yarn_line_ids:
            net_qty = line._compute_line_net_qty(fabric_weight_kg=fabric_weight_kg)
            line.net_yarn_qty = net_qty
            if net_qty > 0:
                line.required_qty = line._get_gross_required_qty(net_qty)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if not self.product_id:
            self.bom_id = False
            return
        self.uom_id = self.product_id.uom_id
        if self._is_batch_assignment_enabled() and self.machine_id:
            cap = self._get_machine_batch_capacity(self.machine_id)
            if cap > 0:
                self.batch_qty = cap

    @api.onchange('bom_id')
    def _onchange_bom_id(self):
        if not self.bom_id:
            return
        if not self.product_id:
            self.product_id = self.bom_id.product_id or self.bom_id.product_tmpl_id.product_variant_id
        if not self.planned_qty or self.planned_qty <= 0:
            self.planned_qty = self.bom_id.product_qty
            self.uom_id = self.bom_id.product_uom_id
        elif not self.uom_id:
            self.uom_id = self.bom_id.product_uom_id
        self._populate_yarn_lines_from_bom()

    @api.onchange('planned_qty', 'uom_id', 'expected_wastage_pct', 'target_gsm', 'target_width', 'fabric_form')
    def _onchange_planned_qty_bom(self):
        if self.state != 'draft':
            return
        if self.bom_id and self.product_id and self.planned_qty > 0:
            self._populate_yarn_lines_from_bom()
        else:
            self._recompute_yarn_lines_from_specs()
        if self._is_batch_assignment_enabled() and self.machine_id:
            cap = self._get_machine_batch_capacity(self.machine_id)
            if cap > 0:
                self.batch_qty = cap

    @api.onchange('machine_id')
    def _onchange_machine_id(self):
        if not self._is_batch_assignment_enabled():
            self.batch_qty = 0.0
            return
        cap = self._get_machine_batch_capacity(self.machine_id)
        if cap > 0:
            self.batch_qty = cap

    @api.onchange('knitting_type')
    def _onchange_knitting_type(self):
        if not self.knitting_type:
            self.machine_id = False
            return
        if self.machine_id and self.machine_id.knitting_type != self.knitting_type:
            self.machine_id = False
        if not self.machine_id:
            free = self._get_free_knitting_machines(self.knitting_type)
            best = self._select_best_machine_for_qty(free, self.planned_qty)
            if best:
                self.machine_id = best
                if self._is_batch_assignment_enabled():
                    cap = self._get_machine_batch_capacity(best)
                    if cap > 0:
                        self.batch_qty = cap
        if self.knitting_type == 'warp' and self.fabric_form == 'tubular':
            self.fabric_form = 'open_width'
            self._onchange_planned_qty_bom()

    @api.constrains('machine_id', 'knitting_type')
    def _check_knitting_machine(self):
        for rec in self:
            if not rec.machine_id:
                continue
            if not rec.machine_id.is_knitting_machine:
                raise ValidationError(self.env._(
                    'Work center "%(machine)s" is not marked as a Knitting Machine.',
                    machine=rec.machine_id.display_name,
                ))
            if rec.machine_id.knitting_type != rec.knitting_type:
                raise ValidationError(self.env._(
                    'Machine "%(machine)s" is configured for %(machine_type)s and cannot be used for %(prog_type)s.',
                    machine=rec.machine_id.display_name,
                    machine_type=dict(
                        rec.machine_id._fields['knitting_type'].selection
                    ).get(rec.machine_id.knitting_type),
                    prog_type=dict(rec._fields['knitting_type'].selection).get(rec.knitting_type),
                ))

    @api.constrains('planned_qty', 'batch_qty')
    def _check_planned_qty(self):
        for rec in self:
            if rec.planned_qty <= 0:
                raise ValidationError(self.env._('Planned quantity must be greater than zero.'))
            if rec.batch_qty < 0:
                raise ValidationError(self.env._('Batch size cannot be negative.'))

    @api.constrains('rpm', 'target_gsm', 'target_width')
    def _check_technical_specs(self):
        for rec in self:
            if any(v < 0 for v in (rec.rpm, rec.target_gsm, rec.target_width)):
                raise ValidationError(self.env._('RPM, GSM, and width cannot be negative.'))

    @api.constrains('expected_wastage_pct')
    def _check_expected_wastage_pct(self):
        for rec in self:
            if rec.expected_wastage_pct < 0 or rec.expected_wastage_pct >= 100:
                raise ValidationError(self.env._('Expected wastage percentage must be at least 0% and less than 100%.'))

    @api.constrains('yarn_line_ids')
    def _check_total_yarn_pct(self):
        for rec in self:
            if rec.state != 'draft' or rec.estimated_fabric_weight <= 0 or not rec.yarn_line_ids:
                continue
            total_pct = sum(rec.yarn_line_ids.mapped('yarn_pct'))
            if total_pct > 100.0001:
                raise ValidationError(self.env._(
                    'Total Yarn Mix %% (%(pct).2f%%) cannot exceed 100%%.',
                    pct=total_pct,
                ))

    @api.depends('product_id', 'product_id.uom_id', 'uom_id')
    def _compute_uom_compatibility_warning(self):
        for rec in self:
            if rec.product_id and rec.uom_id and not rec.uom_id._has_common_reference(rec.product_id.uom_id):
                rec.uom_compatibility_warning = self.env._(
                    'Unit of Measure "%(uom)s" is incompatible with fabric "%(fabric)s" (%(fabric_uom)s).',
                    uom=rec.uom_id.name,
                    fabric=rec.product_id.display_name,
                    fabric_uom=rec.product_id.uom_id.name,
                )
            else:
                rec.uom_compatibility_warning = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('knitting.program') or self.env._('New')
        return super().create(vals_list)

    def action_confirm(self):
        receipt_gated = self._is_create_mo_on_receipt_enabled()
        requisition_required = self._is_material_requisition_enabled()
        redirect_pos = self.env['purchase.order']
        for rec in self:
            if rec.state != 'draft':
                continue
            if not rec.yarn_line_ids:
                raise UserError(self.env._('Please add at least one yarn requirement line before confirming.'))
            rec._check_total_yarn_pct()
            if requisition_required and not rec.requisition_ids.filtered(lambda r: r.state != 'cancelled'):
                raise UserError(self.env._(
                    'Please create a Material Requisition Slip before confirming this programme.'
                ))

            if receipt_gated:
                po_lines = rec.yarn_line_ids.filtered(lambda line: line.shortage_qty > 0)
            else:
                po_lines = rec.yarn_line_ids.filtered(
                    lambda line: line.shortage_qty > 0 and rec._is_mto_enabled_for_product(line.yarn_product_id)
                )

            if po_lines:
                # Avoid creating duplicate RFQs if an open PO already exists for this programme
                open_pos = rec.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
                if not open_pos:
                    created_pos = rec._create_shortage_purchase_orders(po_lines)
                    po_names = ', '.join(created_pos.mapped('name'))
                    rec.message_post(
                        body=self.env._(
                            'Insufficient yarn stock detected upon confirmation. '
                            'Purchase Order(s) automatically created: %(orders)s',
                            orders=po_names,
                        )
                    )
                    redirect_pos |= created_pos
                else:
                    redirect_pos |= open_pos
            rec.state = 'confirmed'
            if (
                receipt_gated
                and not rec.has_active_production
                and not rec.has_yarn_shortage
                and not rec.awaiting_po_receipt
                and rec.purchase_order_ids.filtered(lambda po: po.state in ('purchase', 'done'))
            ):
                rec._create_knitting_order_record(via_receipt=True)

        if receipt_gated and len(self) == 1 and redirect_pos:
            action = {
                'type': 'ir.actions.act_window',
                'name': self.env._('Purchase Orders'),
                'res_model': 'purchase.order',
                'target': 'current',
            }
            if len(redirect_pos) == 1:
                action.update({
                    'name': self.env._('Purchase Order'),
                    'view_mode': 'form',
                    'res_id': redirect_pos.id,
                })
            else:
                action.update({
                    'view_mode': 'list,form',
                    'domain': [('id', 'in', redirect_pos.ids)],
                })
            return action

    def _create_shortage_purchase_orders(self, shortage_lines):
        """Create draft Purchase Orders grouped by vendor for yarn shortages."""
        self.ensure_one()
        vendor_lines = {}
        missing_vendor_yarns = []

        for line in shortage_lines:
            seller = line.yarn_product_id.seller_ids[:1]
            if not seller:
                missing_vendor_yarns.append(line.yarn_product_id.display_name)
                continue
            vendor_lines.setdefault(seller.partner_id, []).append((line, seller))

        if missing_vendor_yarns:
            raise UserError(self.env._(
                'Cannot create Purchase Order automatically. Please set a Vendor on the Purchase tab for:\n- %(yarns)s',
                yarns='\n- '.join(missing_vendor_yarns),
            ))

        created_pos = self.env['purchase.order']
        for vendor, items in vendor_lines.items():
            po_vals = {
                'partner_id': vendor.id,
                'origin': self.name,
                'knitting_program_id': self.id,
                'is_material_po': True,
                'company_id': self.company_id.id,
                'order_line': [
                    fields.Command.create({
                        'product_id': line.yarn_product_id.id,
                        'name': line.yarn_product_id.display_name,
                        'product_qty': line.shortage_qty,
                        'product_uom_id': line.uom_id.id,
                        'price_unit': seller.price or line.yarn_product_id.standard_price,
                        'date_planned': fields.Datetime.now(),
                    })
                    for line, seller in items
                ],
            }
            created_pos |= self.env['purchase.order'].create(po_vals)
        return created_pos

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(self.env._('Cannot cancel a completed knitting programme.'))
            active_mos = rec.production_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            if active_mos:
                raise UserError(self.env._(
                    'Please cancel or complete the active Knitting Order(s) (%(orders)s) '
                    'before cancelling this programme.',
                    orders=', '.join(active_mos.mapped('name')),
                ))
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec.state = 'draft'
