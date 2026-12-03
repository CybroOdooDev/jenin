from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class KnittingProductionLog(models.Model):
    _name = 'knitting.production.log'
    _description = 'Knitting Production Log'
    _order = 'date desc, id desc'

    production_id = fields.Many2one(
        'mrp.production',
        string='Knitting Order',
        required=True,
        ondelete='cascade',
        domain="[('production_type', '=', 'knitting')]",
    )
    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        related='production_id.knitting_program_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Greige Fabric',
        related='production_id.product_id',
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='production_id.company_id',
        store=True,
        readonly=True,
    )
    date = fields.Date(
        string='Date',
        default=fields.Date.context_today,
        required=True,
    )
    machine_id = fields.Many2one(
        'mrp.workcenter',
        string='Knitting Machine',
        domain="[('is_knitting_machine', '=', True)]",
        required=True,
    )
    operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        required=True,
    )
    rpm = fields.Float(string='Machine RPM', default=0.0)
    produced_qty = fields.Float(string='Produced Qty', default=0.0)
    waste_qty = fields.Float(string='Waste Qty', default=0.0)
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit',
        related='production_id.uom_id',
        readonly=True,
    )
    notes = fields.Text(string='Notes')

    @api.onchange('production_id')
    def _onchange_production_id(self):
        if self.production_id:
            if not self.machine_id and self.production_id.knitting_machine_id:
                self.machine_id = self.production_id.knitting_machine_id
            if not self.operator_id and self.production_id.operator_id:
                self.operator_id = self.production_id.operator_id
            if not self.rpm and self.production_id.rpm:
                self.rpm = self.production_id.rpm

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('production_id'):
                mo = self.env['mrp.production'].browse(vals['production_id'])
                if not vals.get('machine_id') and mo.knitting_machine_id:
                    vals['machine_id'] = mo.knitting_machine_id.id
                if not vals.get('operator_id') and mo.operator_id:
                    vals['operator_id'] = mo.operator_id.id
        return super().create(vals_list)

    @api.constrains('rpm', 'produced_qty', 'waste_qty')
    def _check_non_negative_values(self):
        for rec in self:
            if rec.rpm < 0:
                raise ValidationError(_('Machine RPM cannot be negative.'))
            if rec.produced_qty < 0 or rec.waste_qty < 0:
                raise ValidationError(_('Produced quantity and waste quantity cannot be negative.'))
            if rec.produced_qty == 0 and rec.waste_qty == 0:
                raise ValidationError(_('Enter either a Produced Qty or Waste Qty greater than zero.'))
