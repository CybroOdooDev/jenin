Textile Gate Pass
=================

Numbered gate-in / gate-out passes for the Textile ERP. Adapted from the
``gatepass_slip`` module by Cybrosys Techno Solutions (LGPL-3).

What it does
------------
* **Print Gate Pass** button on Receipts and Delivery Orders.
* Number from sequence ``GP/<year>/00001``; date/time and number are stamped on the
  first print and reused on every reprint (slip shows "DUPLICATE").
* Reuses **Transporter**, **LR / GR No.** and **Vehicle No.** from ``textile_purchase``
  (no duplicate vehicle field). Adds Driver Name and Driver Contact on a *Gate Pass* tab.
* Product table with Lot / Batch and unit; shows secondary quantity (e.g. metres)
  automatically if the secondary-unit fields from ``textile_base`` are installed.
* Inward slip says "Supplier", outward slip says "Ship To".

Printing rules
--------------
* Inward (receipt): any time after the transfer is confirmed.
* Outward (delivery): only after the delivery is validated, and never with pending
  quality checks (when ``textile_quality`` is installed).
* Draft, cancelled and internal transfers cannot print a gate pass.

Notes
-----
* The report has no entry in the Print menu on purpose, so numbering and the rules
  above are always applied.
* ``textile_purchase`` makes Transporter / LR / Vehicle read-only once a transfer is
  done. This module keeps them editable on *done deliveries* so the outward pass can
  be completed after validation. Changes are tracked in the chatter.
* If ``gatepass_slip`` was installed in a database, uninstall it first (on a backup).

Install
-------
Copy the folder next to the other textile modules, update the Apps list and install
**Textile Gate Pass**. Needs ``stock`` and ``textile_purchase``.
