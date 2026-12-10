# Repository Guidelines

## Project Structure & Module Organization

This repository contains installable Odoo addons, rather than a standalone application. Addon directories include `textile_base`, `textile_purchase`, `textile_quality`, `textile_knitting`, `textile_weaving`, and `equipment_management`. Each addon keeps its manifest and package initializer at its root; Python business logic lives in `models/`, interface definitions in `views/`, access rules in `security/`, and XML records or demo data in `data/`. Tests live in an addon's `tests/` directory. Declare new files in `__manifest__.py` when Odoo must load them, and add dependencies there when extending another module.

## Build, Test, and Development Commands

There is no repository-level build script or dependency lockfile. Run Odoo with this directory included in `--addons-path` and a configured database. For example, install or update one addon and stop after initialization with `odoo-bin --addons-path=/path/to/odoo/addons,/path/to/Textile-ERP -d textile_dev -i textile_quality --stop-after-init` (use `-u` to update). Run an addon's tests through Odoo with `--test-enable --stop-after-init -i textile_quality`; tests require a reachable Odoo database and the addon dependencies installed. Replace the module name as needed.

## Coding Style & Naming Conventions

Follow the existing Odoo patterns: four spaces for Python indentation, model names in Odoo's dotted lowercase form, model classes in `models/`, and XML/CSV filenames that describe the records they define (for example, `quality_check_views.xml`). Use snake_case for Python fields and methods. Keep module metadata, dependency declarations, and data-file ordering in the manifest explicit. Follow the surrounding XML formatting and reference records by their external IDs.

## Testing Guidelines

Tests use Odoo's `TransactionCase` and `@tagged('post_install', '-at_install')`; name test modules `test_<feature>.py` and methods `test_<number>_<behavior>`. Cover workflow behavior and validation with the relevant addon installed. Run tests in an Odoo test database using the command above; plain `pytest` does not provide the Odoo test environment.

## Commit & Pull Request Guidelines

Recent commits use short, lowercase summaries (for example, `calculation` and `knitting_machine`), while some commits use pull-request merge messages. Prefer a concise imperative summary that identifies the addon or behavior. Pull requests should explain the user-visible change, list affected addons and required dependencies, describe test coverage and results, and include screenshots for interface changes. Mention database or configuration steps when relevant.

## Security & Configuration

Do not commit credentials, database dumps, or local Odoo configuration. Define model access in the addon's `security/ir.access.csv` and groups or record rules in its security XML. Keep dependencies in manifests so installation order and required modules are clear.
