.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Quality
===============

Textile Quality provides quality control points, numeric tolerance and
pass-fail quality checks, receipt and manufacturing quality gates, and
stage-tracked quality alerts for Textile ERP on Odoo 20.

Features
--------

- **Quality Overview Dashboard**: Displays quality teams with active control
  points, checks to do, open alerts, and failed checks.
- **Control Points**: Configures quality control points by product or product
  category, operation type, control per level (Operation, Product, Quantity),
  and trigger frequency (All, Randomly, Periodically).
- **Quality Checks**: Supports Pass - Fail, Measure (with Min/Max tolerance
  evaluation), Instructions, and Take a Picture checks with chatter history.
- **Receipt & Manufacturing Gates**: Blocks stock transfer validation and
  manufacturing order completion until pending quality checks are completed.
- **Quality Alerts & Reporting**: Tracks corrective and preventive actions
  across configurable alert stages and provides Quality Checks Analysis and
  Quality Alerts Analysis views.

Installation
------------

1. Ensure ``textile_base`` is available in your Odoo 20 addons path.
2. Place ``textile_quality`` in your Odoo 20 addons path.
3. Update the Apps list and install **Textile Quality**.

Configuration
-------------

Navigate to ``Quality -> Configuration`` (or
``Textile Management -> Configuration -> Quality``) to configure:

- ``Quality Teams``
- ``Failure Reasons``
- ``Quality Tags``
- ``Alert Stages`` (under ``Quality -> Configuration -> Alert Stages``)

Usage
-----

- **Control Points**: Open ``Quality -> Quality Control -> Control Points`` to
  define inspection rules for receipts, transfers, or manufacturing orders.
- **Quality Checks**: Open ``Quality -> Quality Control -> Quality Checks`` or
  use the ``Quality Checks`` button on transfers and manufacturing orders.
- **Quality Alerts**: Open ``Quality -> Quality Control -> Quality Alerts`` to
  manage root causes, tags, corrective actions, and preventive actions.
- **Reporting**: Open ``Quality -> Reporting -> Quality Checks Analysis`` or
  ``Quality Alerts Analysis``.

License
-------

General Public License, Version 3 (LGPL-3).
(See https://www.gnu.org/licenses/lgpl-3.0.html)

Bug Tracker
-----------

Bugs are tracked on GitHub Issues at
https://github.com/CybroOdoo/CybroAddons/issues. In case of trouble, please
check whether your issue has already been reported.

Credits
-------

Developers
~~~~~~~~~~

* Cybrosys Techno Solutions

Contacts
--------

* Mail Contact: odoo@cybrosys.com
* Website: https://www.cybrosys.com

Maintainer
----------

This module is maintained by Cybrosys Techno Solutions.

