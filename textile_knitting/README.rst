================
Textile Knitting
================

End-to-end knitting operations management for Textile ERP on Odoo 20.

Features
--------

* **Knitting Planning**: Plan weft and warp knitting programmes with fabric specifications, GSM, width, fabric form, knit structures, and yarn requirements.
* **Batch-Split Knitting Orders**: Generate and track Manufacturing Orders (``mrp.production``) directly from confirmed knitting programmes.
* **Floor Operations**: Record production logs (roll/kg output, operator, RPM, run hours, waste) and machine breaks / downtime reasons.
* **Material Requisitions & Shortages**: Manage yarn material requisitions, track stock availability, and trigger shortage purchase orders.
* **Analytics & Reporting**: Live Knitting Operations Dashboard, pivot/graph analysis views, and printable PDF/XLSX reports via wizard.
* **Role-Based Security**: Separate access levels for Floor Operators (``Operator``), Planners (``Planner``), and Managers (``Manager``).

Installation
------------

1. Place ``textile_knitting`` in your Odoo addons path alongside ``textile_base`` and ``textile_hr``.
2. Update the Apps list and install **Textile Knitting**.

Configuration
-------------

Navigate to **Textile Configuration -> Knitting** to manage **Break Reasons** and **Knit Structures**.

Usage
-----

1. Create a Knitting Programme under **Knitting -> Knitting Planning** and confirm it.
2. Issue yarn via **Knitting -> Material Requisitions** (and create shortage purchase orders when needed).
3. Split into **Knitting -> Knitting Orders**, log output and downtime under **Knitting -> Production Logs** and **Knitting -> Machine Breaks**, and review KPIs on **Knitting -> Dashboard** or **Reporting -> Knitting -> Knitting Programme**.

License
-------

LGPL-3

Bug Tracker
-----------

Bugs are tracked on GitHub Issues.

Credits
-------

* `Cybrosys Techno Solutions <https://www.cybrosys.com>`_

Contacts
--------

* Email: odoo@cybrosys.com
* Website: https://www.cybrosys.com

Maintainer
----------

This module is maintained by Cybrosys Techno Solutions.
