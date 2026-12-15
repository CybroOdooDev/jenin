# -*- coding: utf-8 -*-
"""Logging shared by the textile lab, so that problems can be traced in the server log."""
import logging

from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


def blocked(records, message):
    """The UserError to raise when an action is refused, after writing the reason to the log.

    Usage: ``raise blocked(self, self.env._("..."))``
    """
    _logger.warning("Blocked %s (uid %s): %s", records, records.env.uid, message.replace('\n', ' '))
    return UserError(message)
