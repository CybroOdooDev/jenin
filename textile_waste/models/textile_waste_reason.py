from odoo import fields, models


class TextileWasteReason(models.Model):
    """Standardized reason codes for textile manufacturing and QC waste."""

    _name = 'textile.waste.reason'
    _description = 'Textile Waste Reason'
    _order = 'name'

    name = fields.Char(string='Reason', required=True, translate=True)
    code = fields.Char(string='Code')
    default_waste_type = fields.Selection(
        selection=[
            ('usable', 'Usable / Recyclable'),
            ('saleable', 'Saleable Scrap / Seconds'),
            ('disposal', 'Non-Recoverable / Disposal'),
        ],
        string='Default Waste Type',
        default='saleable',
        required=True,
    )
    active = fields.Boolean(default=True)
