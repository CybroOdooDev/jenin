from odoo import _
from odoo.exceptions import UserError


def pre_init_hook(env):
    legacy = env['ir.module.module'].sudo().search([
        ('name', 'in', [
            'textile_manufacturing_cost', 'textile_manufacturing_expense_cost',
            'textile_manufacturing_payroll_cost', 'textile_manufacturing_subcontract_cost',
        ]),
        ('state', 'in', ['installed', 'to install', 'to upgrade', 'to remove']),
    ])
    if legacy:
        raise UserError(_(
            'Textile Costing cannot be installed alongside the previous textile costing addons: %s. '
            'They own existing views, jobs, access rules and data. Migrate those records before installing this addon.',
            ', '.join(legacy.mapped('name')),
        ))
