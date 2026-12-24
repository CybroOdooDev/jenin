.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Gate Pass
=================

Textile Gate Pass issues sequentially numbered inward and outward gate pass
slips for Textile ERP receipts and delivery orders on Odoo 20.

Features
--------

- **Print Gate Pass Action**: Adds a ``Print Gate Pass`` button on confirmed
  receipts and validated delivery orders.
- **Unique Numbering & Timestamping**: Assigns sequence ``GP/<year>/00001``
  and the first-issue timestamp once, preserving them across reprints while
  incrementing ``Times Printed``, logging chatter notes, and marking reprints
  as ``(DUPLICATE)``.
- **Transport & Driver Details**: Reuses ``Transporter``, ``LR / GR No.``, and
  ``Vehicle No.`` from ``textile_base`` and adds ``Driver Name``,
  ``Driver Contact``, and ``Include Product Details`` on the ``Gate Pass`` tab.
- **Printing Rules & QC Gate**: Allows inward gate passes after transfer
  confirmation, restricts outward gate passes to ``Done`` deliveries, blocks
  draft/cancelled/internal transfers, and blocks outward passes with pending
  quality checks when ``textile_quality`` is installed.
- **A5 QWeb PDF Slip**: Prints product lines with ``Lot / Batch``, unit of
  measure, optional secondary-unit quantities when secondary UoM fields are
  available, outward fabric specifications (``Shade``, ``GSM``, ``Width``),
  and four signature blocks.

Installation
------------

1. Ensure ``textile_base`` is available in your Odoo 20 addons path.
2. Place ``textile_gatepass`` in your Odoo 20 addons path.
3. Update the Apps list and install **Textile Gate Pass**.

Configuration
-------------

Gate pass sequence ``Textile Gate Pass`` (prefix ``GP/%(year)s/``) and A5
Portrait paper format ``Textile Gate Pass (A5)`` are installed automatically.
To customize numbering, open ``Settings -> Technical -> Sequences`` in
developer mode and edit the ``textile.gatepass`` sequence.

Usage
-----

1. Open ``Inventory -> Operations -> Receipts`` (after confirming) or
   ``Inventory -> Operations -> Deliveries`` (once validated as ``Done``).
2. Enter transport and driver details on the **Gate Pass** tab if needed.
   ``Transporter``, ``LR / GR No.``, and ``Vehicle No.`` remain editable on
   validated outward deliveries for final dispatch entry.
3. Click **Print Gate Pass** in the form header to assign the gate pass number
   and download the A5 PDF slip.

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
