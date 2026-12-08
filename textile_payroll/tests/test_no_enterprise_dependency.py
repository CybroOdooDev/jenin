import ast
from pathlib import Path
import unittest


class TestCommunityDependencies(unittest.TestCase):
    def test_manifest_dependencies(self):
        root = Path(__file__).resolve().parents[2]
        denied = {
            "planning", "hr_payroll", "hr_payroll_account", "hr_work_entry_contract",
            "hr_contract", "documents", "approvals", "studio", "sign", "appointment",
            "marketing_automation", "helpdesk", "field_service", "quality_control",
        }
        for manifest in sorted(root.rglob("__manifest__.py")):
            if manifest.parent.name == "textile_hr_planning":
                allowed = {"planning"}
            else:
                allowed = set()
            dependencies = set(ast.literal_eval(manifest.read_text(encoding="utf-8")).get("depends", []))
            with self.subTest(manifest=manifest.relative_to(root)):
                self.assertFalse(dependencies & (denied - allowed))
                if manifest.parent.name == "textile_payroll":
                    self.assertLessEqual(dependencies, {"textile_hr", "hr", "hr_attendance", "mail"})


if __name__ == "__main__":
    unittest.main()
