# Textile Costing

This addon combines manufacturing, payroll, employee expense and subcontract cost reporting. It requires Odoo Community's manufacturing accounting, employee expenses and subcontract purchasing addons, plus `textile_payroll`.

The previous four addons are not dependencies. Installing them beside this addon would register duplicate model extensions, views and scheduled jobs, so installation is blocked while any of them is installed or scheduled for installation, upgrade or removal.

**Existing databases:** The old addons own database records and user data. Do not uninstall them simply to bypass the check: uninstalling Odoo addons can remove their data. A tested data and external-ID migration is required before switching an existing database. Keep the legacy addons and their data until that migration is complete.

For a fresh test database, install this addon and run its tests with `--test-enable --test-tags /textile_costing`. The module uses all four sets of features and therefore installs their dependencies together.
