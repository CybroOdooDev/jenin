# Changelog

## 20.0.1.0.0

- Textile HR supports Odoo Community without Planning. The optional `textile_hr_planning` bridge adds the Planning shortcut on Enterprise.
- On existing Enterprise databases, update the Apps list and install the bridge in the same run as the Textile HR upgrade (`-i textile_hr_planning -u textile_hr`). Odoo auto-installs the bridge when installing its dependencies together. The bridge reassigns the legacy menu's external ID before loading the menu, preserving the underlying record. An upgrade of Textile HR alone removes the old menu through Odoo's usual XML data cleanup. Installing the bridge later recreates it.
- Integrations that refer to the menu by external ID should use `textile_hr_planning.textile_planning_menu`.
