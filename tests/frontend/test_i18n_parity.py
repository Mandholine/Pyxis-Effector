"""Strict 1:1 translation key and placeholder parity tests for PyxisNodes/web/i18n.js."""

import json
import re
import unittest
from typing import Dict, List, Set, Tuple

from tests.helpers import WEB_DIR


_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def _extract_translations() -> Tuple[Dict[str, Dict[str, str]], Dict[str, List[str]]]:
    """Parse the TRANSLATIONS object literal from i18n.js into dictionaries and key lists."""
    source = (WEB_DIR / "i18n.js").read_text(encoding="utf-8")
    marker = "const TRANSLATIONS = "
    start_idx = source.find(marker)
    if start_idx == -1:
        raise AssertionError("Could not find 'const TRANSLATIONS =' in web/i18n.js")

    brace_start = source.find("{", start_idx)
    if brace_start == -1:
        raise AssertionError("Could not find opening brace for TRANSLATIONS")

    depth = 0
    in_string = False
    escaped = False
    end_idx = -1
    for i in range(brace_start, len(source)):
        ch = source[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i + 1
                    break

    if end_idx == -1:
        raise AssertionError("Could not locate closing brace for TRANSLATIONS")

    raw_block = source[brace_start:end_idx]
    json_ready = re.sub(r"(\s+)(es|en)\s*:", r'\1"\2":', raw_block)
    json_ready = re.sub(r",(\s*[}\]])", r"\1", json_ready)

    key_lists: Dict[str, List[str]] = {"es": [], "en": []}

    def _collect_keys(pairs):
        obj = {}
        keys_in_block = [k for k, _ in pairs]
        for k, v in pairs:
            obj[k] = v
        if "es" not in obj and "en" not in obj and len(keys_in_block) > 100:
            if not key_lists["es"]:
                key_lists["es"] = keys_in_block
            else:
                key_lists["en"] = keys_in_block
        return obj

    parsed = json.loads(json_ready, object_pairs_hook=_collect_keys)
    return parsed, key_lists


class TestI18nParity(unittest.TestCase):
    """Ensure Spanish ('es') and English ('en') translation tables keep strict 1:1 parity."""

    @classmethod
    def setUpClass(cls):
        cls.translations, cls.key_lists = _extract_translations()

    def test_es_and_en_key_parity(self):
        """Verify 1:1 key identity between Spanish and English translation dictionaries."""
        self.assertIn("es", self.translations)
        self.assertIn("en", self.translations)

        es_keys = set(self.translations["es"].keys())
        en_keys = set(self.translations["en"].keys())
        self.assertGreater(len(es_keys), 500)

        missing_in_en = sorted(es_keys - en_keys)
        missing_in_es = sorted(en_keys - es_keys)

        self.assertEqual(missing_in_en, [], msg=f"Keys in 'es' missing from 'en': {missing_in_en}")
        self.assertEqual(missing_in_es, [], msg=f"Keys in 'en' missing from 'es': {missing_in_es}")

    def test_all_translation_values_are_non_empty_strings(self):
        """Ensure every translation value in both 'es' and 'en' is a non-empty string."""
        empty_entries = []
        for lang in ("es", "en"):
            for key, value in self.translations[lang].items():
                if not isinstance(value, str) or not value.strip():
                    empty_entries.append(f"{lang}.{key}")
        self.assertEqual(empty_entries, [], msg=f"Empty or non-string i18n entries: {empty_entries}")

    def test_interpolation_placeholder_parity(self):
        """Ensure {token} placeholders match across 'es' and 'en' for every shared key."""
        es_dict = self.translations["es"]
        en_dict = self.translations["en"]
        mismatches = []

        for key in sorted(es_dict.keys()):
            if key not in en_dict:
                continue
            es_tokens: Set[str] = set(_PLACEHOLDER_RE.findall(str(es_dict[key])))
            en_tokens: Set[str] = set(_PLACEHOLDER_RE.findall(str(en_dict[key])))
            if es_tokens != en_tokens:
                mismatches.append(f"{key}: es={sorted(es_tokens)} vs en={sorted(en_tokens)}")

        self.assertEqual(
            mismatches,
            [],
            msg="Interpolation placeholder mismatches:\n" + "\n".join(mismatches),
        )


if __name__ == "__main__":
    unittest.main()
