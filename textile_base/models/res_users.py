from odoo import api, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _clear_legacy_customer_home_action(self):
        """Clear the legacy orphan Customers home action so Odoo opens the default Textile app."""
        customer_action = self.env.ref(
            'textile_base.textile_customer_action',
            raise_if_not_found=False,
        )
        if customer_action:
            self.sudo().search([
                ('action_id', '=', customer_action.id),
            ]).write({'action_id': False})
