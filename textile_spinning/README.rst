.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Spinning
================

Textile Spinning manages spinning production planning, fiber mixing ratios,
stage-wise machine routing, yarn manufacturing orders, raw fiber material
requisitions, shift production tracking, and dashboard analytics on Odoo 20.

Features
--------

- **Spinning Planning**: Calculates raw fiber requirements, blend percentages,
  realization percentages, byproduct/waste lines, and 7-stage routing
  operations (Blow Room, Carding, Draw Frame, Combing, Simplex/Roving,
  Ring Frame, and Winding/Autoconer).
- **Yarn Manufacturing & Work Orders**: Generates manufacturing orders and
  work center operations from confirmed spinning plans, with optional batch
  splitting across machines.
- **Material Requisitions**: Manages raw fiber requests and stock issuance,
  or generates purchase orders for fiber shortages with automatic MO creation
  upon receipt validation.
- **Shift Production**: Tracks shift-wise produced yarn, waste, downtime, and
  operator timers (Start, Pause, Stop).
- **Sales & Purchase Integration**: Creates spinning plans from confirmed
  sales order lines and links fiber purchase orders to generated spinning
  manufacturing orders.
- **Dashboard & Reporting**: Provides an interactive OWL Spinning Dashboard
  and Material Requisition PDF reports.

Installation
------------

1. Place ``textile_spinning`` and its dependencies (``textile_base``,
   ``web``, ``mail``, ``hr``, ``mrp``, ``stock``, ``purchase``, ``sale``) in
   your Odoo 20 addons path.
2. Update the Apps list in Odoo 20.
3. Install **Textile Spinning**.

No additional third-party PyPI packages are required beyond standard Odoo 20
dependencies.

Configuration
-------------

Navigate to ``Textile Management -> Configuration -> Settings`` to configure:

- **Textile Modules**: Enable ``Spinning``.
- **Production Workflow**: Configure ``Material Requisition Slips``,
  ``Create MO on Receipt Validation``, and ``Batch Assignment``.

Usage
-----

- **Spinning Planning**: Open
  ``Textile Management -> Production -> Spinning -> Spinning Planning`` to
  define target yarn, fiber mixing lines, and routing operations.
- **Material Requisitions**: Open ``Material Requisitions`` to submit,
  approve, and issue raw fiber or create shortage purchase orders.
- **Shift Production**: Open ``Shift Production`` to record produced
  quantities, waste, and downtime per shift and operator.
- **Dashboard**: Open ``Dashboard`` under ``Spinning`` to monitor live KPIs,
  trends, machine output, and active manufacturing orders.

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
