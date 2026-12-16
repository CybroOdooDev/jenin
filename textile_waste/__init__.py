from . import models


def uninstall_hook(env):
    """Purge orphan mail records belonging to textile.waste."""
    env['mail.followers'].sudo().search([('res_model', '=', 'textile.waste')]).unlink()
    env['mail.activity'].sudo().search([('res_model', '=', 'textile.waste')]).unlink()
    env['mail.message'].sudo().search([('model', '=', 'textile.waste')]).unlink()
