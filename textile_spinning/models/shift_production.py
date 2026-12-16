from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TextileSpinningShiftEntry(models.Model):
    _name = 'textile.spinning.shift.entry'
    _description = 'Spinning Shift Production Entry'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )

    date = fields.Date(
        string='Date',
        default=fields.Date.context_today,
        required=True,
    )

    shift = fields.Selection([
        ('shift_a', 'Shift A (Morning)'),
        ('shift_b', 'Shift B (Evening)'),
        ('shift_c', 'Shift C (Night)'),
    ], string='Shift', default='shift_a', required=True)

    production_id = fields.Many2one(
        'mrp.production',
        string='Spinning Order',
        required=True,
        ondelete='cascade',
        domain="[('spinning_plan_id', '!=', False)]",
    )

    spinning_plan_id = fields.Many2one(
        'textile.spinning.plan',
        string='Spinning Planning',
        related='production_id.spinning_plan_id',
        store=True,
        readonly=True,
    )

    workorder_id = fields.Many2one(
        'mrp.workorder',
        string='Work Order',
        domain="[('production_id', '=', production_id)]",
    )

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Machine / Work Center',
        required=True,
    )

    yarn_id = fields.Many2one(
        'product.product',
        string='Yarn',
        related='production_id.product_id',
        store=True,
        readonly=True,
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='production_id.company_id',
        store=True,
        readonly=True,
    )

    operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
    )

    produced_qty = fields.Float(
        string='Produced Qty',
        default=0.0,
    )

    waste_qty = fields.Float(
        string='Waste Qty',
        default=0.0,
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='production_id.uom_id',
        readonly=True,
    )

    downtime_minutes = fields.Float(
        string='Downtime (min)',
        default=0.0,
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
    ], string='Status', default='draft')

    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.spinning.shift.entry'
                ) or 'New'
            if vals.get('production_id') and not vals.get('workcenter_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                wo = self._get_default_workorder(mo)
                if wo:
                    vals.setdefault('workorder_id', wo.id)
                    if wo.workcenter_id:
                        vals['workcenter_id'] = wo.workcenter_id.id
        return super().create(vals_list)

    @staticmethod
    def _get_default_workorder(production):
        if not production or not production.workorder_ids:
            return production.workorder_ids[:0]
        ring_wo = production.workorder_ids.filtered(
            lambda w: 'ring' in (w.name or '').lower() or 'spin' in (w.name or '').lower()
        )
        return (ring_wo or production.workorder_ids)[-1:]

    @api.onchange('production_id')
    def _onchange_production_id(self):
        if not self.production_id:
            self.workorder_id = False
            return
        wo = self._get_default_workorder(self.production_id)
        if wo:
            self.workorder_id = wo
            if wo.workcenter_id:
                self.workcenter_id = wo.workcenter_id

    @api.onchange('workorder_id')
    def _onchange_workorder_id(self):
        if self.workorder_id and self.workorder_id.workcenter_id:
            self.workcenter_id = self.workorder_id.workcenter_id

    @api.constrains('produced_qty', 'waste_qty', 'downtime_minutes')
    def _check_non_negative(self):
        for rec in self:
            if (
                rec.produced_qty < 0
                or rec.waste_qty < 0
                or rec.downtime_minutes < 0
            ):
                raise ValidationError(_(
                    'Produced Qty, Waste Qty, and Downtime cannot be negative.'
                ))

    def action_confirm(self):
        for rec in self:
            if rec.produced_qty <= 0 and rec.waste_qty <= 0:
                raise UserError(_('Please enter Produced Qty or Waste Qty before confirming.'))
            rec.state = 'confirmed'
            if rec.waste_qty > 0 and 'textile.waste' in self.env and rec.yarn_id:
                self.env['textile.waste']._create_from_source(
                    'textile.spinning.shift.entry',
                    rec.id,
                    {
                        'company_id': rec.company_id.id,
                        'date': rec.date,
                        'stage': 'spinning',
                        'production_id': rec.production_id.id,
                        'workcenter_id': rec.workcenter_id.id,
                        'operator_id': rec.operator_id.id,
                        'product_id': rec.yarn_id.id,
                        'source_product_id': rec.yarn_id.id,
                        'quantity': rec.waste_qty,
                        'source_ref': rec.name,
                        'notes': rec.notes,
                    },
                )

    def action_reset_to_draft(self):
        self.write({'state': 'draft'})
