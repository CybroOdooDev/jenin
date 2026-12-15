# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged

from ..models.textile_colour import delta_e_2000, hex_to_lab


@tagged('post_install', '-at_install')
class TestColour(TransactionCase):

    def test_01_white_and_black(self):
        for code, lightness in (('#FFFFFF', 100.0), ('#000000', 0.0)):
            L, a, b = hex_to_lab(code)
            self.assertAlmostEqual(L, lightness, delta=0.01)
            self.assertAlmostEqual(a, 0.0, delta=0.01)
            self.assertAlmostEqual(b, 0.0, delta=0.01)

    def test_02_accepted_code_formats(self):
        self.assertEqual(hex_to_lab('#FF0000'), hex_to_lab('ff0000'))
        self.assertEqual(hex_to_lab('#F00'), hex_to_lab('#FF0000'))
        self.assertEqual(hex_to_lab('  #FF0000 '), hex_to_lab('#FF0000'))

    def test_03_invalid_codes(self):
        for code in (False, None, '', 'red', '#12', '#GGGGGG', '#1234567'):
            self.assertIsNone(hex_to_lab(code), code)

    def test_04_published_ciede2000_values(self):
        """Reference pairs from the published CIEDE2000 test data (Sharma et al.)."""
        for first, second, expected in (
                ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
                ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
                ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492)):
            self.assertAlmostEqual(delta_e_2000(first, second), expected, places=4)

    def test_05_same_colour_and_symmetry(self):
        red, blue = hex_to_lab('#F50505'), hex_to_lab('#0505F5')
        self.assertAlmostEqual(delta_e_2000(red, red), 0.0)
        self.assertAlmostEqual(delta_e_2000(red, blue), delta_e_2000(blue, red))
        self.assertGreater(delta_e_2000(red, blue), 40.0)
