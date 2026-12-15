# -*- coding: utf-8 -*-
"""Dyeing / printing orders: manufacturing orders driven by a lab recipe."""
import logging

from odoo import Command, api, fields, models
from odoo.fields import Domain

from .textile_colour import delta_e_2000, hex_to_lab
from .textile_fastness import STANDARD_TESTS
from .textile_log import blocked

_logger = logging.getLogger(__name__)


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    is_dyeing_order = fields.Boolean(string='Dyeing Order')
    dye_process_type = fields.Selection(
        [('dyeing', 'Dyeing'), ('printing', 'Printing')], string='Process', default='dyeing')
    dye_recipe_id = fields.Many2one(
        'textile.lab.recipe', string='Recipe', tracking=True, domain="[('state', '=', 'approved')]")
    shade_id = fields.Many2one(related='dye_recipe_id.shade_id', string='Shade', store=True)
    dye_partner_id = fields.Many2one(
        'res.partner', string='Buyer', domain="[('is_customer', '=', True)]",
        help="Set for production for a buyer; needs the buyer's approved sample for this shade.")
    greige_product_id = fields.Many2one(
        'product.product', string='Greige Fabric', domain=[('is_material', '=', True)])
    greige_tracking = fields.Selection(related='greige_product_id.tracking', string='Greige Tracking')
    greige_lot_id = fields.Many2one(
        'stock.lot', string='Greige Lot', copy=False, domain="[('product_id', '=', greige_product_id)]")
    dye_machine_id = fields.Many2one('mrp.workcenter', string='Dyeing Machine')
    liquor_ratio = fields.Float(
        compute='_compute_liquor_ratio', store=True, readonly=False,
        help="Litres of water per kg of fabric. Defaults from the recipe.")
    liquor_volume = fields.Float(string='Liquor (L)', compute='_compute_liquor_volume')
    lab_to_bulk_factor = fields.Float(
        string='Lab-to-Bulk Factor', default=1.0, digits=(6, 3),
        help="Applied to dyes only; chemicals stay as in the recipe.")
    preparation_process_ids = fields.Many2many(
        'textile.lab.process', 'mrp_production_preparation_process_rel', string='Preparation Steps',
        domain=[('process_type', '=', 'preparation')])
    finishing_process_ids = fields.Many2many(
        'textile.lab.process', 'mrp_production_finishing_process_rel', string='Finishing Steps',
        domain=[('process_type', '=', 'finishing')])
    qc_hex = fields.Char(string='Measured Colour', copy=False,
                         help="Colour read from the dyed or printed fabric.")
    qc_delta_e = fields.Float(string='Delta E', digits=(16, 2), compute='_compute_qc_delta_e')
    qc_within_tolerance = fields.Boolean(string='Within Tolerance', compute='_compute_qc_delta_e')
    qc_remarks = fields.Char(string='QC Remarks', copy=False)
    qc_fastness_ids = fields.One2many('textile.lab.fastness', 'production_id', string='Fastness Tests')
    dye_qc_reached = fields.Boolean(compute='_compute_dye_qc_stage')
    dye_qc_open = fields.Boolean(compute='_compute_dye_qc_stage')
    dye_qc_done = fields.Boolean(compute='_compute_dye_qc_stage')
    finished_weight = fields.Float(string='Finished Weight (kg)', copy=False)
    process_loss_percent = fields.Float(
        string='Dyeing Process Loss %', digits=(16, 2), compute='_compute_dye_process_loss')
    dye_has_additions = fields.Boolean(compute='_compute_dye_has_additions')

    @api.depends('dye_recipe_id')
    def _compute_liquor_ratio(self):
        for order in self:
            order.liquor_ratio = order.dye_recipe_id.liquor_ratio

    @api.depends('product_qty', 'uom_id', 'liquor_ratio')
    def _compute_liquor_volume(self):
        for order in self:
            order.liquor_volume = order._dye_weight() * order.liquor_ratio

    @api.depends('qc_hex', 'shade_id.hex_code')
    def _compute_qc_delta_e(self):
        threshold = self.env['textile.lab.dip']._delta_e_threshold()
        for order in self:
            measured, target = hex_to_lab(order.qc_hex), hex_to_lab(order.shade_id.hex_code)
            delta = delta_e_2000(measured, target) if measured and target else None
            order.qc_delta_e = delta or 0.0
            order.qc_within_tolerance = delta is not None and delta <= threshold

    @api.depends('workorder_ids.state', 'workorder_ids.textile_stage', 'state')
    def _compute_dye_qc_stage(self):
        for order in self:
            qc = order.workorder_ids.filtered(lambda w: w.textile_stage == 'qc')[:1]
            before = order.workorder_ids.filtered(lambda w: w.textile_stage in ('preparation', 'process'))
            ready = bool(qc) and all(w.state in ('done', 'cancel') for w in before)
            done = qc.state == 'done'
            order.dye_qc_done = done
            order.dye_qc_reached = done or ready
            order.dye_qc_open = ready and not done and order.state not in ('done', 'cancel')

    @api.depends('finished_weight', 'product_qty', 'uom_id')
    def _compute_dye_process_loss(self):
        for order in self:
            weight = order._dye_weight()
            order.process_loss_percent = (
                (weight - order.finished_weight) / weight * 100.0 if weight and order.finished_weight else 0.0)

    @api.depends('move_raw_ids.product_uom_qty', 'move_raw_ids.quantity', 'move_raw_ids.state', 'state')
    def _compute_dye_has_additions(self):
        for order in self:
            order.dye_has_additions = bool(order.is_dyeing_order and order.state != 'draft' and order._dye_additions())

    @api.depends('is_dyeing_order')
    def _compute_bom_id(self):
        # The recipe supplies the components of a dyeing order, not a bill of materials.
        dyeing = self.filtered('is_dyeing_order')
        dyeing.bom_id = False
        super(MrpProduction, self - dyeing)._compute_bom_id()

    # -- Weights and components -------------------------------------------------

    def _kg_to(self, qty_kg, uom):
        kg = self.env.ref('uom.product_uom_kgm')
        return kg._compute_quantity(qty_kg, uom) if kg._has_common_reference(uom) else qty_kg

    def _dye_weight(self):
        """Quantity of the order in kg."""
        kg = self.env.ref('uom.product_uom_kgm')
        uom = self.uom_id
        if uom and kg._has_common_reference(uom):
            return uom._compute_quantity(self.product_qty, kg)
        return self.product_qty

    def _dye_components(self):
        """Quantity per product: the greige fabric, then the dyes and chemicals of the recipe."""
        self.ensure_one()
        weight = self._dye_weight()
        greige = self.greige_product_id
        needed = {greige: self._kg_to(weight, greige.uom_id)}
        for line in self.dye_recipe_id.line_ids:
            if line.basis == 'owf':
                qty = weight * line.amount / 100.0
            else:
                qty = weight * self.liquor_ratio * line.amount / 1000.0
            product = line.product_id
            if product.material_kind == 'dye':
                qty *= self.lab_to_bulk_factor or 1.0
            needed[product] = needed.get(product, 0.0) + self._kg_to(qty, product.uom_id)
        return needed

    def _dye_component_commands(self):
        return [
            Command.create(self._get_move_raw_values(product, qty, product.uom_id))
            for product, qty in self._dye_components().items() if product.type == 'consu' and qty]

    @api.onchange('is_dyeing_order', 'dye_recipe_id', 'greige_product_id', 'product_id', 'product_qty',
                  'liquor_ratio', 'lab_to_bulk_factor')
    def _onchange_dye_components(self):
        if (self.is_dyeing_order and self.state == 'draft' and self.dye_recipe_id and self.greige_product_id
                and self.product_id and self.product_qty > 0):
            self.move_raw_ids = [Command.clear()] + self._dye_component_commands()

    @api.onchange('greige_product_id')
    def _onchange_greige_product_id(self):
        # The greige fabric stands in as the product until Confirm creates its shade variant.
        if self.is_dyeing_order and self.state == 'draft' and self.greige_product_id:
            self.product_id = self.greige_product_id
        if self.greige_lot_id.product_id != self.greige_product_id:
            self.greige_lot_id = False

    def _get_product_catalog_domain(self):
        domain = super()._get_product_catalog_domain()
        if self.is_dyeing_order:
            domain &= Domain('is_material', '=', True)
        return domain

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_dyeing_order', self.env.context.get('default_is_dyeing_order')) and not vals.get('product_id'):
                vals['product_id'] = vals.get('greige_product_id')
        return super().create(vals_list)

    # -- Dyed variant -------------------------------------------------------------

    def _get_dyed_variant(self):
        """The variant of the greige fabric in the shade of the recipe, created if it is new.

        Done with elevated rights: dyeing staff may not edit products themselves.
        """
        self.ensure_one()
        greige = self.greige_product_id.sudo()
        template = greige.product_tmpl_id
        attribute = self.env.ref('textile_lab.product_attribute_shade').sudo()
        value = self.shade_id._get_attribute_value()
        line = template.attribute_line_ids.filtered(lambda l: l.attribute_id == attribute)
        if not line:
            # Added alone first, so the existing product and its stock become the greige variant.
            line = self.env['product.template.attribute.line'].sudo().create({
                'product_tmpl_id': template.id, 'attribute_id': attribute.id,
                'value_ids': [Command.set(self.env.ref('textile_lab.product_attribute_value_greige').ids)],
            })
        if value not in line.value_ids:
            _logger.info("Dyeing order %s: adding shade %s to product '%s' (template id %s)",
                         self.name, self.shade_id.display_name, template.name, template.id)
            line.value_ids = [Command.link(value.id)]
        others = greige.product_template_attribute_value_ids.product_attribute_value_id.filtered(
            lambda v: v.attribute_id != attribute)
        variant = template.product_variant_ids.filtered(
            lambda p: p.product_template_attribute_value_ids.product_attribute_value_id == others | value)[:1]
        if not variant:
            raise blocked(self, self.env._(
                "Could not create the '%(shade)s' variant of '%(product)s'.",
                shade=self.shade_id.display_name, product=template.name))
        if not variant.default_code and greige.default_code:
            variant.default_code = '%s-%s' % (greige.default_code, (self.shade_id.hex_code or '').lstrip('#').upper())
        return self.env['product.product'].browse(variant.id)

    def _set_dyed_product(self, variant):
        quantity, uom = self.product_qty, self.uom_id
        self.product_id = variant
        # Changing the product resets the quantity, so it is put back afterwards.
        self.env.flush_all()
        self.write({'uom_id': uom.id, 'product_qty': quantity})

    # -- Confirm ----------------------------------------------------------------

    def _check_dye_order(self):
        self.ensure_one()
        recipe = self.dye_recipe_id
        if recipe.state != 'approved':
            raise blocked(self, self.env._("Select an approved recipe."))
        greige = self.greige_product_id
        if not greige:
            raise blocked(self, self.env._("Select the greige fabric."))
        if greige.tracking == 'serial':
            raise blocked(self, self.env._("Track '%s' by lots, not by serial numbers.", greige.display_name))
        if self.shade_id.attribute_value_id in greige.product_template_attribute_value_ids.product_attribute_value_id \
                and self.shade_id.attribute_value_id:
            raise blocked(self, self.env._(
                "'%(fabric)s' already has the shade '%(shade)s'.",
                fabric=greige.display_name, shade=self.shade_id.display_name))
        if greige.tracking and not self.greige_lot_id:
            raise blocked(self, self.env._("Select the greige lot of '%s'.", greige.display_name))
        if self.dye_partner_id and not self.env['textile.lab.dip'].search_count([
                ('flow_type', '=', 'buyer'), ('partner_id', '=', self.dye_partner_id.id),
                ('shade_id', '=', self.shade_id.id), ('state', '=', 'approved')]):
            raise blocked(self, self.env._(
                "%(buyer)s has no approved sample for shade '%(shade)s'. Get buyer approval before bulk production.",
                buyer=self.dye_partner_id.name, shade=self.shade_id.name))
        if greige.is_storable:
            available = self.env['stock.quant']._get_available_quantity(
                greige, self.location_src_id, lot_id=self.greige_lot_id or None)
            needed = self._kg_to(self._dye_weight(), greige.uom_id)
            if greige.uom_id.compare(available, needed) < 0:
                raise blocked(self, self.env._(
                    "Not enough greige fabric in stock: %(available).2f %(uom)s available, %(needed).2f needed.",
                    available=available, needed=needed, uom=greige.uom_id.name))

    def _dye_workorder_values(self):
        """One work order per real step, in the order they are done."""
        self.ensure_one()
        steps = []
        for process in self.preparation_process_ids.sorted('sequence'):
            steps.append(('preparation', process.name,
                          process.workcenter_id or self.env.ref('textile_lab.workcenter_preparation')))
        printing = self.dye_process_type == 'printing'
        machine = self.dye_machine_id or self.env.ref(
            'textile_lab.workcenter_printing' if printing else 'textile_lab.workcenter_dyeing')
        steps.append(('process', self.env._("Printing") if printing else self.env._("Dyeing"), machine))
        steps.append(('qc', self.env._("Lab & QC"), self.env.ref('textile_lab.workcenter_qc')))
        for process in self.finishing_process_ids.sorted('sequence'):
            steps.append(('finishing', process.name,
                          process.workcenter_id or self.env.ref('textile_lab.workcenter_finishing')))
        return [{
            'name': name, 'textile_stage': stage, 'workcenter_id': workcenter.id, 'sequence': index * 10,
        } for index, (stage, name, workcenter) in enumerate(steps, start=1)]

    def action_confirm(self):
        dyeing = self.filtered(lambda o: o.is_dyeing_order and o.state == 'draft')
        for order in dyeing:
            order._check_dye_order()
            order._set_dyed_product(order._get_dyed_variant())
            skipped = [p.display_name for p, qty in order._dye_components().items() if qty and p.type != 'consu']
            if skipped:
                _logger.warning("Dyeing order %s: materials left out because they are not goods: %s",
                                order.name, ', '.join(skipped))
            if not order.move_raw_ids:
                order.move_raw_ids = order._dye_component_commands()
            if not order.workorder_ids.filtered('textile_stage'):
                order.workorder_ids = [Command.create(values) for values in order._dye_workorder_values()]
        res = super().action_confirm()
        for order in dyeing:
            for move in order.move_raw_ids:
                move.dye_recipe_qty = move.product_uom_qty
            order.action_assign()
            move = order.move_raw_ids.filtered(lambda m: m.product_id == order.greige_product_id)[:1]
            if move and order.greige_lot_id:
                order._set_greige_lot(move, move.product_uom_qty)
            _logger.info("Dyeing order %s confirmed: recipe %s, product id %s, %s %s, %s work orders (uid %s)",
                         order.name, order.dye_recipe_id.display_name, order.product_id.id,
                         order.product_qty, order.uom_id.name, len(order.workorder_ids), self.env.uid)
            unreserved = order.move_raw_ids.filtered(lambda m: m.product_id.is_storable and m.state != 'assigned')
            if unreserved:
                _logger.warning("Dyeing order %s: not fully reserved, check the stock of: %s",
                                order.name, ', '.join(unreserved.product_id.mapped('display_name')))
        return res

    def _set_greige_lot(self, move, qty):
        move.move_line_ids.unlink()
        move.move_line_ids = [Command.create(dict(
            move._prepare_move_line_vals(), lot_id=self.greige_lot_id.id, quantity=qty))]

    # -- Lab & QC ---------------------------------------------------------------

    def action_add_qc_tests(self):
        for order in self:
            existing = order.qc_fastness_ids.mapped('test')
            order.qc_fastness_ids = [
                Command.create({'test': test, 'required_grade': grade})
                for test, grade in STANDARD_TESTS if test not in existing]

    def _check_dye_qc(self):
        self.ensure_one()
        if not hex_to_lab(self.qc_hex):
            raise blocked(self, self.env._(
                "Enter the measured colour code in the Lab & QC tab of %s (e.g. #1F3A93).", self.name))
        if not self.qc_within_tolerance:
            raise blocked(self, self.env._(
                "Delta E %.2f is above the accepted limit. Choose QC Fail and correct the shade.", self.qc_delta_e))
        open_tests = self.qc_fastness_ids.filtered(lambda t: t.required and t.result != 'pass')
        if open_tests:
            labels = dict(open_tests._fields['test'].selection)
            raise blocked(self, self.env._(
                "These tests are not passed yet: %s.", ', '.join(labels[t.test] for t in open_tests)))

    def action_qc_pass(self):
        self.ensure_one()
        self.workorder_ids.filtered(lambda w: w.textile_stage == 'qc').button_finish()
        _logger.info("Dyeing order %s passed QC: Delta E %.2f (uid %s)", self.name, self.qc_delta_e, self.env.uid)

    def action_qc_fail(self):
        """Back to the machine; the failed result stays in the history and is tested again."""
        self.ensure_one()
        if not self.dye_qc_open:
            raise blocked(self, self.env._("The order is not at the Lab & QC step."))
        self.message_post(body=self.env._(
            "QC failed. Measured colour %(hex)s, Delta E %(delta).2f. %(remarks)s",
            hex=self.qc_hex or '-', delta=self.qc_delta_e, remarks=self.qc_remarks or ''))
        _logger.info("Dyeing order %s failed QC: colour %s, Delta E %.2f (uid %s)",
                     self.name, self.qc_hex or '-', self.qc_delta_e, self.env.uid)
        self.qc_fastness_ids.write({'achieved_grade': 0.0, 'result': 'pending'})
        self.write({'qc_hex': False, 'qc_remarks': False})
        qc = self.workorder_ids.filtered(lambda w: w.textile_stage == 'qc')
        qc.end_all()
        qc.write({'state': 'blocked'})
        process = self.workorder_ids.filtered(lambda w: w.textile_stage == 'process')[:1]
        process.write({'state': 'ready'})
        process.button_start()

    # -- Recipe feedback --------------------------------------------------------

    def _dye_additions(self):
        """Quantity used above the recipe, per product, in the product's unit."""
        extra = {}
        for move in self.move_raw_ids.filtered(lambda m: m.state != 'cancel'):
            used = move.quantity if move.state == 'done' else move.product_uom_qty
            added = move.uom_id._compute_quantity(used - move.dye_recipe_qty, move.product_id.uom_id, round=False)
            extra[move.product_id] = extra.get(move.product_id, 0.0) + added
        return {
            product: qty for product, qty in extra.items()
            if product != self.greige_product_id and product.uom_id.compare(qty, 0.0) > 0}

    def action_recipe_from_additions(self):
        """Copy the recipe into a new draft version that includes the materials added to this order."""
        self.ensure_one()
        additions = self._dye_additions()
        if not additions:
            raise blocked(self, self.env._("No materials were added to this order."))
        action = self.dye_recipe_id.action_new_version()
        new = self.env['textile.lab.recipe'].browse(action['res_id'])
        new.formulation_method = 'correction'
        kg = self.env.ref('uom.product_uom_kgm')
        weight = self._dye_weight() or 1.0
        volume = self.liquor_volume or 1.0
        for product, amount in additions.items():
            qty = (product.uom_id._compute_quantity(amount, kg, round=False)
                   if kg._has_common_reference(product.uom_id) else amount)
            line = new.line_ids.filtered(lambda l: l.product_id == product)[:1]
            if line and line.basis == 'gpl':
                line.amount += qty * 1000.0 / volume
            elif line:
                line.amount += qty / weight * 100.0
            elif product.material_kind == 'chemical':
                new.line_ids = [Command.create({'product_id': product.id, 'basis': 'gpl', 'amount': qty * 1000.0 / volume})]
            else:
                new.line_ids = [Command.create({'product_id': product.id, 'basis': 'owf', 'amount': qty / weight * 100.0})]
        return action

    # -- Produce ----------------------------------------------------------------

    def _check_dye_stock(self):
        """Stop before stock would go negative."""
        self.ensure_one()
        needed, reserved = {}, {}
        for move in self.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.product_id.is_storable):
            product = move.product_id
            used = move.quantity if move.picked else move.product_uom_qty
            needed[product] = needed.get(product, 0.0) + move.uom_id._compute_quantity(used, product.uom_id)
            reserved[product] = reserved.get(product, 0.0) + move.uom_id._compute_quantity(move.quantity, product.uom_id)
        short = []
        for product, qty in needed.items():
            lot = self.greige_lot_id if product == self.greige_product_id else None
            # What is free, plus what this order has already reserved.
            available = self.env['stock.quant']._get_available_quantity(
                product, self.location_src_id, lot_id=lot, allow_negative=True) + reserved[product]
            if product.uom_id.compare(available, qty) < 0:
                short.append(self.env._(
                    "%(product)s: %(needed).3f %(uom)s needed, %(available).3f available",
                    product=product.display_name, needed=qty, available=max(available, 0.0), uom=product.uom_id.name))
        if short:
            raise blocked(self, self.env._("Not enough stock to produce:\n%s", "\n".join(short)))

    def _prepare_dye_output(self):
        self.ensure_one()
        pending = self.workorder_ids.filtered(lambda w: w.state not in ('done', 'cancel'))
        if pending:
            raise blocked(self, self.env._(
                "Complete these work orders first: %s.", ', '.join(pending.sorted('sequence').mapped('name'))))
        if self.finished_weight <= 0:
            raise blocked(self, self.env._("Enter the finished weight in the Output tab."))
        self._check_dye_stock()
        self.qty_producing = self._kg_to(self.finished_weight, self.uom_id)
        if self.product_id.tracking == 'lot' and not self.lot_producing_ids:
            lot = self.env['stock.lot'].create(
                {'name': self.name, 'product_id': self.product_id.id, 'shade_id': self.shade_id.id})
            self.lot_producing_ids = [Command.set(lot.ids)]
        for move in self.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel') and not m.picked):
            if move.product_id == self.greige_product_id and self.greige_lot_id:
                self._set_greige_lot(move, move.product_uom_qty)
            else:
                move.quantity = move.product_uom_qty
            move.picked = True

    def button_mark_done(self):
        dyeing = self.filtered(lambda o: o.is_dyeing_order and o.state not in ('done', 'cancel'))
        if not dyeing:
            return super().button_mark_done()
        if dyeing != self:
            raise blocked(self, self.env._("Produce dyeing orders separately from other manufacturing orders."))
        for order in dyeing:
            order._prepare_dye_output()
        res = super(MrpProduction, self.with_context(skip_backorder=True, skip_consumption=True)).button_mark_done()
        self.lot_producing_ids.shade_id = self.shade_id if len(self) == 1 else False
        for order in dyeing:
            _logger.info("Dyeing order %s produce: state %s, finished %.3f kg, process loss %.2f%% (uid %s)",
                         order.name, order.state, order.finished_weight, order.process_loss_percent, self.env.uid)
        return res


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    textile_stage = fields.Selection(
        [('preparation', 'Preparation'), ('process', 'Dyeing / Printing'), ('qc', 'Lab & QC'),
         ('finishing', 'Finishing')], string='Dyeing Stage', readonly=True)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_dyeing_step(self):
        """Without all its steps a dyeing order cannot pass Lab & QC or be produced."""
        for workorder in self:
            order = workorder.production_id
            if workorder.textile_stage and order.is_dyeing_order and order.state not in ('draft', 'cancel'):
                raise blocked(self, self.env._(
                    "'%(step)s' is a step of dyeing order %(order)s and cannot be deleted. "
                    "Cancel the order if it is not needed.",
                    step=workorder.name, order=order.name))

    def _check_dye_sequence(self):
        """Steps of a dyeing order are done in order."""
        for workorder in self.filtered(lambda w: w.textile_stage and w.production_id.is_dyeing_order
                                       and w.state not in ('done', 'cancel')):
            earlier = workorder.production_id.workorder_ids.filtered(
                lambda w: w.textile_stage and (w.sequence, w.id) < (workorder.sequence, workorder.id)
                and w.state not in ('done', 'cancel') and w not in self)
            if earlier:
                raise blocked(self, self.env._(
                    "Complete '%(earlier)s' before '%(step)s'.",
                    earlier=earlier.sorted('sequence')[0].name, step=workorder.name))

    def _log_dye_step(self, action):
        for workorder in self.filtered('textile_stage'):
            _logger.info("Dyeing order %s: %s step '%s' (state %s, uid %s)",
                         workorder.production_id.name, action, workorder.name, workorder.state, self.env.uid)

    def button_start(self, raise_on_invalid_state=False):
        self._check_dye_sequence()
        self._log_dye_step('start')
        return super().button_start(raise_on_invalid_state=raise_on_invalid_state)

    def button_finish(self):
        self._check_dye_sequence()
        for workorder in self.filtered(lambda w: w.textile_stage == 'qc' and w.state not in ('done', 'cancel')
                                       and w.production_id.is_dyeing_order):
            workorder.production_id._check_dye_qc()
        self._log_dye_step('finish')
        return super().button_finish()
