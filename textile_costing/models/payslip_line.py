from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PayslipLine(models.Model):
    _inherit = 'textile.payslip.line'

    textile_allocate_to_manufacturing = fields.Boolean(
        string='Allocate to Manufacturing', default=False,
        help='Include this manual earning in the employee work-time allocation. Deductions cannot be allocated.',
    )

    @api.constrains('textile_allocate_to_manufacturing', 'category', 'code')
    def _check_manufacturing_allocation(self):
        for line in self:
            if line.textile_allocate_to_manufacturing and (line.code != 'MANUAL' or line.category != 'earning'):
                raise ValidationError(_('Only manual earning lines can be allocated to manufacturing.'))
