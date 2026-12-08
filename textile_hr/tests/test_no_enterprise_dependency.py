import ast
from pathlib import Path
import unittest


ENTERPRISE_DEPENDENCIES = {
    "planning",
    "hr_payroll",
    "hr_payroll_account",
    "hr_work_entry_contract",
    "documents",
    "approvals",
    "studio",
    "sign",
    "appointment",
    "marketing_automation",
    "helpdesk",
    "field_service",
    "quality_control",
}


class TestNoEnterpriseDependency(unittest.TestCase):
    def test_manifest_dependencies(self):
        root = Path(__file__).resolve().parents[2]
        manifests = sorted(root.rglob("__manifest__.py"))
        self.assertTrue(manifests, f"No add-on manifests found in {root}")
        for manifest in manifests:
            with self.subTest(manifest=manifest.relative_to(root)):
                dependencies = set(ast.literal_eval(manifest.read_text(encoding="utf-8")).get("depends", []))
                denied = dependencies & ENTERPRISE_DEPENDENCIES
                if manifest.parent == root / "textile_hr_planning":
                    denied.discard("planning")
                self.assertFalse(denied, f"Enterprise dependencies: {', '.join(sorted(denied))}")


if __name__ == "__main__":
    unittest.main()
