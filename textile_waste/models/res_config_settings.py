from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """Expose Waste Store Location in Textile Management Settings."""

    _inherit = 'res.config.settings'

    textile_waste_location_id = fields.Many2one(
        related='company_id.textile_waste_location_id',
        readonly=False,
    )
