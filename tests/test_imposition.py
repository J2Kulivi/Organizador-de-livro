import unittest

from core.calculator import calculate_adjustment
from core.imposition import BindingMode, impose_booklet, page_label
from core.page_manager import parse_blank_positions


class TestBooklet(unittest.TestCase):
    def test_adjustment_22(self):
        result = calculate_adjustment(22)
        self.assertEqual(result["blank_pages"], 2)
        self.assertEqual(result["total_pages"], 24)
        self.assertEqual(result["sheets"], 6)

    def test_four_pages_saddle_stitch(self):
        result = impose_booklet(4)
        self.assertEqual(result["sheets"][0]["front"], [4, 1])
        self.assertEqual(result["sheets"][0]["back"], [2, 3])

    def test_twenty_two_pages_cover_lock(self):
        result = impose_booklet(22)
        self.assertEqual(result["total_pages"], 24)
        self.assertEqual(result["blank_count"], 2)
        self.assertEqual(result["sheets"][0]["front"], [22, 1])
        self.assertEqual(result["sheets"][0]["back"], [2, "BRANCA 23"])
        self.assertEqual(result["sheets"][-1]["front"], [14, 11])

    def test_separate_cover_with_inside_blanks_does_not_shift_body(self):
        result = impose_booklet(
            page_count=6,
            binding_mode=BindingMode.SADDLE_STITCH,
            separate_cover=True,
            blank_inside_front_cover=True,
            blank_inside_back_cover=True,
            spine_thickness_mm=2.5,
        )
        self.assertIsNotNone(result["cover"])
        self.assertEqual(result["cover"]["front_cover"], 1)
        self.assertEqual(result["cover"]["back_cover"], 6)
        self.assertTrue(str(result["cover"]["inside_front"]).startswith("BRANCA"))
        self.assertTrue(str(result["cover"]["inside_back"]).startswith("BRANCA"))
        self.assertEqual(result["sheets"][0]["front"], [5, 2])
        self.assertEqual(result["sheets"][0]["back"], [3, 4])
        self.assertEqual(result["total_pages"], 8)
        self.assertEqual(result["blank_count"], 2)

    def test_two_pages_separate_cover(self):
        result = impose_booklet(page_count=2, separate_cover=True)
        self.assertEqual(result["sheets"], [])
        self.assertEqual(result["cover"]["front_cover"], 1)
        self.assertEqual(result["cover"]["back_cover"], 2)
        self.assertEqual(result["total_pages"], 2)

    def test_perfect_bound_signatures(self):
        result = impose_booklet(
            page_count=10,
            binding_mode=BindingMode.PERFECT_BOUND,
            signature_size=4,
            separate_cover=True,
        )
        # 10 páginas -> capa (1, 10), miolo (2..9 = 8 págs -> 2 cadernos de 4 págs)
        self.assertEqual(len(result["sheets"]), 2)
        self.assertEqual(result["sheets"][0]["signature"], 1)
        self.assertEqual(result["sheets"][0]["front"], [5, 2])
        self.assertEqual(result["sheets"][1]["signature"], 2)
        self.assertEqual(result["sheets"][1]["front"], [9, 6])

    def test_short_edge_flip_reverses_back(self):
        result = impose_booklet(4, flip_mode="short_edge")
        self.assertEqual(result["sheets"][0]["back"], [3, 2])

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            calculate_adjustment(0)
        with self.assertRaises(ValueError):
            calculate_adjustment(True)
        with self.assertRaises(ValueError):
            impose_booklet(True)
        with self.assertRaises(ValueError):
            impose_booklet(4, paper_thickness_mm=-0.1)
        with self.assertRaises(ValueError):
            impose_booklet(4, spine_thickness_mm=-1.0)
        with self.assertRaises(ValueError):
            parse_blank_positions("5, abc")

    def test_page_label_and_manual_parser(self):
        self.assertEqual(page_label("BRANCA 12"), "BRANCA")
        self.assertEqual(page_label(7), "7")
        self.assertEqual(parse_blank_positions("12, 5, 5"), [5, 12])


if __name__ == "__main__":
    unittest.main()
