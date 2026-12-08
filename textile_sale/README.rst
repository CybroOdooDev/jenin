Textile Sales (Phase 1)
=======================

Menu: Textile Management > Sales (Quotations, Sales Orders, Dispatches, Invoices).

* Order: broker, agent, commission %, transporter.
* Lines: shade, GSM, width (composition from the product).
* Confirm checks that the partner is a Buyer and that fabric lines are complete
  (greige: GSM and width; finished: also shade).
* Delivery gets the transporter and shows the fabric details, also on the gate pass.
* A failed quality check blocks a sales delivery.

Setup
-----

1. Set each fabric's Material Type, and its Invoicing Policy to Delivered quantities.
2. To inspect before dispatch, create a Quality Control Point on the Delivery Orders
   operation type.

Not included: production link, quantity tolerance, commission report, roll-wise packing.

Tests
-----

``odoo-bin -d <test_db> -i textile_sale --test-tags /textile_sale --stop-after-init``
