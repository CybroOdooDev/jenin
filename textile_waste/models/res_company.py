from odoo import fields, models


class ResCompany(models.Model):
    """Add Waste Store location setting on company."""

    _inherit = 'res.company'

    textile_waste_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Waste Store Location',
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', id)]",
        check_company=True,
        help='Default internal stock location where usable or saleable textile waste is stored.',
    )
