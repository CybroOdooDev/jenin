from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    production_type = fields.Selection(
        selection=[
            ('standard', 'Standard Manufacturing'),
            ('knitting', 'Knitting Order'),
        ],
        string='Production Type',
        default='standard',
        required=True,
        tracking=True,
    )
    knitting_program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        readonly=True,
        copy=False,
        tracking=True,
    )
    knitting_type = fields.Selection(
        selection=[
            ('weft', 'Weft Knitting'),
            ('warp', 'Warp Knitting'),
        ],
        string='Knitting Type',
        default='weft',
        tracking=True,
    )
    knitting_machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        domain="[('is_knitting_machine', '=', True), ('knitting_type', '=', knitting_type)]",
        tracking=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        tracking=True,
    )
    rpm = fields.Float(string='Target RPM', tracking=True)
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
        string='Knit Structure',
        tracking=True,
    )
    fabric_form = fields.Selection(
        selection=[
            ('tubular', 'Tubular'),
            ('open_width', 'Open Width'),
            ('piece', 'Piece / Trim'),
        ],
        string='Fabric Form',
        default='tubular',
        tracking=True,
    )
    target_gsm = fields.Float(string='Target GSM')
    target_width = fields.Float(
        string='Target Width (in)',
        help='Flat tube width in inches for Tubular fabric, or full open width for Open Width fabric.',
    )
    expected_wastage_pct = fields.Float(
        string='Expected Wastage (%)',
        default=0.0,
        tracking=True,
        help='Planned knitting wastage percentage copied from the Knitting Programme.',
    )

    production_log_ids = fields.One2many(
        'knitting.production.log',
        'production_id',
        string='Production Logs',
    )
    machine_break_ids = fields.One2many(
        'knitting.machine.break',
        'production_id',
        string='Machine Breaks',
    )

    log_count = fields.Integer(
        string='Production Logs Count',
        compute='_compute_knitting_metrics',
        store=True,
    )
    total_logged_qty = fields.Float(
        string='Total Logged Qty',
        compute='_compute_knitting_metrics',
        store=True,
    )
    total_waste_qty = fields.Float(
        string='Total Waste Qty',
        compute='_compute_knitting_metrics',
        store=True,
    )
    process_loss_pct = fields.Float(
        string='Process Loss (%)',
        compute='_compute_knitting_metrics',
        store=True,
    )
    wastage_variance_pct = fields.Float(
        string='Wastage Variance (%)',
        compute='_compute_knitting_metrics',
        store=True,
        help='Difference between Actual Process Loss % and Expected Wastage % (positive means over allowance).',
    )
    avg_rpm = fields.Float(
        string='Average RPM',
        compute='_compute_knitting_metrics',
        store=True,
    )
    break_count = fields.Integer(
        string='Breaks Count',
        compute='_compute_knitting_metrics',
        store=True,
    )
    total_break_minutes = fields.Float(
        string='Total Stoppage (Min)',
        compute='_compute_knitting_metrics',
        store=True,
    )

    @api.depends(
        'production_log_ids.produced_qty',
        'production_log_ids.waste_qty',
        'production_log_ids.rpm',
        'machine_break_ids.duration_minutes',
        'expected_wastage_pct',
    )
    def _compute_knitting_metrics(self):
        for mo in self:
            logs = mo.production_log_ids
            breaks = mo.machine_break_ids
            mo.log_count = len(logs)
            mo.total_logged_qty = sum(logs.mapped('produced_qty'))
            mo.total_waste_qty = sum(logs.mapped('waste_qty'))
            total_input = mo.total_logged_qty + mo.total_waste_qty
            mo.process_loss_pct = (mo.total_waste_qty / total_input * 100.0) if total_input > 0 else 0.0
            mo.wastage_variance_pct = (mo.process_loss_pct - mo.expected_wastage_pct) if total_input > 0 else 0.0
            rpm_logs = logs.filtered(lambda l: l.rpm > 0)
            mo.avg_rpm = (sum(rpm_logs.mapped('rpm')) / len(rpm_logs)) if rpm_logs else 0.0
            mo.break_count = len(breaks)
            mo.total_break_minutes = sum(breaks.mapped('duration_minutes'))

    @api.onchange('knitting_type')
    def _onchange_knitting_type(self):
        if self.knitting_machine_id and self.knitting_machine_id.knitting_type != self.knitting_type:
            self.knitting_machine_id = False
        if self.knitting_type == 'warp' and self.fabric_form == 'tubular':
            self.fabric_form = 'open_width'

    @api.constrains('production_type', 'knitting_type', 'knitting_machine_id')
    def _check_knitting_machine_type(self):
        for mo in self:
            if mo.production_type != 'knitting' or not mo.knitting_machine_id:
                continue
            if not mo.knitting_machine_id.is_knitting_machine:
                raise ValidationError(_(
                    'Work center "%s" is not marked as a Knitting Machine.'
                ) % mo.knitting_machine_id.display_name)
            if mo.knitting_machine_id.knitting_type != mo.knitting_type:
                raise ValidationError(_(
                    'Machine "%s" is configured for %s and cannot be used for %s.'
                ) % (
                    mo.knitting_machine_id.display_name,
                    dict(mo.knitting_machine_id._fields['knitting_type'].selection).get(mo.knitting_machine_id.knitting_type),
                    dict(mo._fields['knitting_type'].selection).get(mo.knitting_type),
                ))

    @api.constrains('rpm', 'target_gsm', 'target_width')
    def _check_knitting_specs(self):
        for mo in self:
            if any(v < 0 for v in (mo.rpm, mo.target_gsm, mo.target_width)):
                raise ValidationError(_('RPM, GSM, and width cannot be negative.'))

    @api.constrains('expected_wastage_pct')
    def _check_expected_wastage_pct(self):
        for mo in self:
            if mo.expected_wastage_pct < 0 or mo.expected_wastage_pct >= 100:
                raise ValidationError(_('Expected wastage percentage must be at least 0% and less than 100%.'))

    def _apply_preferred_yarn_lots(self):
        """Prefer programme-specified yarn lots on reserved raw move lines when available."""
        Quant = self.env['stock.quant']
        for mo in self:
            for move in mo.move_raw_ids:
                lot = move.knitting_program_line_id.preferred_lot_id
                if not lot or move.product_id.tracking != 'lot' or len(move.move_line_ids) != 1:
                    continue
                ml = move.move_line_ids
                if ml.lot_id == lot:
                    continue
                avail = Quant._get_available_quantity(move.product_id, move.location_id, lot_id=lot)
                if avail >= ml.quantity:
                    ml.write({'lot_id': lot.id})

    def action_confirm(self):
        res = super().action_confirm()
        for mo in self:
            if mo.production_type == 'knitting' and mo.knitting_program_id:
                if mo.knitting_program_id.state == 'confirmed':
                    mo.knitting_program_id.state = 'in_progress'
        return res

    def action_start(self):
        res = super().action_start()
        for mo in self:
            if mo.production_type == 'knitting' and mo.knitting_program_id:
                if mo.knitting_program_id.state == 'confirmed':
                    mo.knitting_program_id.state = 'in_progress'
        return res

    def action_start_knitting(self):
        """Validate machine/operator, reserve yarn (preferring programme lots), and start knitting."""
        for mo in self:
            if mo.production_type != 'knitting':
                continue
            if not mo.knitting_machine_id:
                raise UserError(_('Please assign a Knitting Machine before starting production.'))
            if not mo.operator_id:
                raise UserError(_('Please assign an Operator before starting production.'))
            if mo.state == 'draft':
                mo.action_confirm()
            if mo.state == 'confirmed':
                mo.action_assign()
                mo._apply_preferred_yarn_lots()
                mo.action_start()
            if mo.knitting_program_id and mo.knitting_program_id.state == 'confirmed':
                mo.knitting_program_id.state = 'in_progress'
            running_logs = mo.production_log_ids.filtered(lambda l: l.state == 'running')
            if not running_logs:
                resumable_log = mo.production_log_ids.filtered(lambda l: l.state in ('draft', 'paused'))[:1]
                if resumable_log:
                    resumable_log.write({
                        'machine_id': mo.knitting_machine_id.id,
                        'operator_id': mo.operator_id.id,
                        'rpm': mo.rpm,
                    })
                    resumable_log.action_start()
                else:
                    log = self.env['knitting.production.log'].create({
                        'production_id': mo.id,
                        'machine_id': mo.knitting_machine_id.id,
                        'operator_id': mo.operator_id.id,
                        'rpm': mo.rpm,
                    })
                    log.action_start()

    def button_mark_done(self):
        for mo in self:
            if mo.production_type == 'knitting':
                open_breaks = mo.machine_break_ids.filtered(lambda b: not b.end_time)
                if open_breaks:
                    raise UserError(_(
                        'Please record End Time for all open machine breaks before completing the Knitting Order.'
                    ))
                if not mo.production_log_ids:
                    raise UserError(_(
                        'Please record a Production Log with Produced Qty or Waste Qty before producing.'
                    ))
                empty_logs = mo.production_log_ids.filtered(
                    lambda l: l.produced_qty <= 0 and l.waste_qty <= 0
                )
                if empty_logs:
                    raise UserError(_(
                        'Please enter Produced Qty or Waste Qty in the Production Log before producing.'
                    ))
                active_logs = mo.production_log_ids.filtered(
                    lambda l: l.state in ('draft', 'running', 'paused')
                )
                if active_logs:
                    active_logs.action_stop()
                if not mo.qty_producing and mo.total_logged_qty > 0:
                    mo.qty_producing = mo.total_logged_qty

        res = super().button_mark_done()
        for mo in self:
            if mo.production_type == 'knitting' and mo.knitting_program_id:
                program = mo.knitting_program_id
                non_cancelled = program.production_ids.filtered(lambda p: p.state != 'cancel')
                if non_cancelled and all(p.state == 'done' for p in non_cancelled):
                    program.state = 'done'
        return res

    def _get_backorder_mo_vals(self):
        vals = super()._get_backorder_mo_vals()
        if self.production_type == 'knitting':
            vals.update({
                'production_type': 'knitting',
                'knitting_program_id': self.knitting_program_id.id,
                'knitting_type': self.knitting_type,
                'knitting_machine_id': self.knitting_machine_id.id,
                'operator_id': self.operator_id.id,
                'rpm': self.rpm,
                'knit_structure_id': self.knit_structure_id.id,
                'fabric_form': self.fabric_form,
                'target_gsm': self.target_gsm,
                'target_width': self.target_width,
                'expected_wastage_pct': self.expected_wastage_pct,
            })
        return vals

    def action_view_production_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Production Logs'),
            'res_model': 'knitting.production.log',
            'view_mode': 'list,form',
            'domain': [('production_id', '=', self.id)],
            'context': {
                'default_production_id': self.id,
                'default_machine_id': self.knitting_machine_id.id,
                'default_operator_id': self.operator_id.id,
                'default_rpm': self.rpm,
            },
        }

    def action_view_machine_breaks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Machine Breaks'),
            'res_model': 'knitting.machine.break',
            'view_mode': 'list,form',
            'domain': [('production_id', '=', self.id)],
            'context': {
                'default_production_id': self.id,
                'default_machine_id': self.knitting_machine_id.id,
                'default_operator_id': self.operator_id.id,
            },
        }