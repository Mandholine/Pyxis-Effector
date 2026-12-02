# -*- coding: utf-8 -*-
"""Regression tests for technical manual encoding (no UTF-8 BOM) and title extraction.

Verifies that all markdown chapters under docs/en and docs/es are stored as UTF-8
without BOM, that DocsService._build_docs_index extracts clean chapter titles without
numeric filename fallbacks, and that utf-8-sig reading tolerates BOM if encountered.
"""

import os
import sys
import tempfile
import unittest

_PYXIS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "PyxisNodes"))
_SRC_DIR = os.path.join(_PYXIS_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from services.docs_service import DocsService


class TestManualEncodingAndTitles(unittest.TestCase):
    """Validates UTF-8 without BOM and clean chapter title parsing for docs/."""

    def test_no_utf8_bom_in_manual_chapters(self):
        """Ensure every .md file in docs/en and docs/es starts without UTF-8 BOM."""
        docs_root = os.path.join(_PYXIS_ROOT, "docs")
        for lang in ("en", "es"):
            lang_dir = os.path.join(docs_root, lang)
            self.assertTrue(os.path.isdir(lang_dir), f"Missing docs dir: {lang_dir}")
            for fname in sorted(os.listdir(lang_dir)):
                if not fname.lower().endswith(".md"):
                    continue
                fpath = os.path.join(lang_dir, fname)
                with open(fpath, "rb") as f:
                    prefix = f.read(3)
                self.assertNotEqual(
                    prefix,
                    b"\xef\xbb\xbf",
                    f"UTF-8 BOM detected in {lang}/{fname}; must be UTF-8 without BOM.",
                )

    def test_toc_titles_have_no_numeric_prefix_fallback(self):
        """Verify _build_docs_index extracts clean H1 titles for all 12 chapters."""
        docs_service = DocsService(docs_root_dir=os.path.join(_PYXIS_ROOT, "docs"))
        expected_en = {
            "03 Basics.md": "Basics",
            "06 Shapes.md": "Shapes",
            "08 Functions.md": "Functions",
        }
        toc_en, map_en = docs_service._build_docs_index("en", force=True)
        self.assertEqual(len(toc_en), 12)
        self.assertEqual(len(map_en), 69)
        titles_en = {ch["file"]: ch["title"] for ch in toc_en}
        for fname, expected in expected_en.items():
            self.assertEqual(titles_en.get(fname), expected)

        toc_es, map_es = docs_service._build_docs_index("es", force=True)
        self.assertEqual(len(toc_es), 12)
        self.assertEqual(len(map_es), 69)
        titles_es = {ch["file"]: ch["title"] for ch in toc_es}
        for fname, expected in expected_en.items():
            self.assertEqual(titles_es.get(fname), expected)

    def test_utf8_sig_resilience_against_bom(self):
        """Verify _build_docs_index and get_doc_chapter strip BOM if present."""
        with tempfile.TemporaryDirectory() as tmpdir:
            es_dir = os.path.join(tmpdir, "es")
            os.makedirs(es_dir, exist_ok=True)
            sample_path = os.path.join(es_dir, "03 Basics.md")
            with open(sample_path, "wb") as f:
                f.write(b"\xef\xbb\xbf# Basics\n\nSample text.\n")

            docs_service = DocsService(docs_dir_provider=lambda lang=None: es_dir)

            toc, _ = docs_service._build_docs_index("es", force=True)
            self.assertEqual(len(toc), 1)
            self.assertEqual(toc[0]["title"], "Basics")

            res = docs_service.get_doc_chapter("03 Basics.md", "es")
            self.assertTrue(res["success"])
            self.assertTrue(res["content"].startswith("# Basics"))


if __name__ == "__main__":
    unittest.main()
