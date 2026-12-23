.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Weaving
===============

Textile Weaving manages weaving planning, warping, sizing, loom production,
material requisitions, shift production tracking, dashboard analytics, and
grey fabric reporting on Odoo 20.

Features
--------

- **Weaving Planning**: Calculates warp, weft, beam sections, and sizing
  recipes from fabric specifications (EPI, PPI, width, GSM, yarn counts, and
  waste percentages).
- **Weaving Orders & Work Orders**: Generates manufacturing orders and work
  center operations from confirmed weaving plans, including batch splitting
  across looms.
- **Material Requisitions**: Requests and issues yarn from stock before
  starting weaving, or generates purchase orders for yarn shortages with
  automatic MO creation upon receipt validation.
- **Shift Production**: Tracks shift-wise produced meters, waste, downtime,
  and operator timers (Start, Pause, Stop).
- **Sales & Purchase Integration**: Creates weaving plans from confirmed
  sales order lines and links yarn purchase orders to generated weaving
  manufacturing orders.
- **Dashboard & Reporting**: Provides an interactive OWL Weaving Dashboard,
  pivot and graph reporting views, and PDF reports.

Installation
------------

1. Place ``textile_weaving`` and its dependencies (``textile_base``,
   ``textile_hr``, ``web``, ``mail``, ``mrp``, ``stock``, ``purchase``,
   ``sale``) in your Odoo 20 addons path.
2. Update the Apps list in Odoo 20.
3. Install **Textile Weaving**.

No additional third-party PyPI packages are required beyond standard Odoo 20
dependencies.

Configuration
-------------

Navigate to ``Textile Management -> Configuration -> Settings`` to configure:

- **Textile Modules**: Enable ``Weaving``.
- **Production Workflow**: Configure ``Material Requisition Slips``,
  ``Create MO on Receipt Validation``, and ``Batch Assignment``.

Usage
-----

- **Weaving Planning**: Open
  ``Textile Management -> Production -> Weaving -> Weaving Planning`` to
  define fabric specifications, warp/weft yarn lines, and routing operations.
- **Material Requisitions**: Open ``Material Requisitions`` to submit,
  approve, and issue yarn or create shortage purchase orders.
- **Weaving Orders & Work Orders**: Track generated manufacturing orders and
  operations under ``Weaving Orders`` and ``Work Orders``.
- **Shift Production**: Open ``Shift Production`` to record produced
  quantities, waste, and downtime per shift and operator.
- **Dashboard & Reporting**: Open ``Dashboard`` under ``Weaving`` for live
  KPIs, or ``Textile Management -> Reporting -> Weaving`` for analysis views.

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
