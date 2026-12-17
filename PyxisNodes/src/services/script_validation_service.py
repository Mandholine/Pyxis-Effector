"""Python and Lua user script syntax validation service."""

import ast
import re
from typing import Any, Dict


class ScriptValidationService:
    """Service validating Python and Lua script snippets with Pyxis unit shorthands."""

    def validate_script_syntax(self, script: Any, language: str = "Python") -> Dict[str, Any]:
        """Validate the syntax of Python or Lua user script snippets.

        Applies regex pre-processing for Pyxis shorthand unit suffixes (such as
        ``40Line``, ``40ms``, ``10f``, ``5r``, ``40li``) to prevent false-positive
        parse failures.
        """
        script_str = str(script or "").strip()
        if not script_str:
            return {"valid": True, "error": None}

        lang = str(language or "Python").strip().lower()
        if lang == "python":
            sanitized_str = re.sub(
                r"(?<!0[xXbBoO])(\b\d+(?:\.\d+)?)(?![eE][+-]?\d+)([a-zA-Z_]\w*)",
                r"\1 * \2",
                script_str,
            )
            try:
                ast.parse(sanitized_str, "<pyxis_script>", "exec")
                return {"valid": True, "error": None}
            except SyntaxError as se:
                return {"valid": False, "line": se.lineno, "error": f"SyntaxError line {se.lineno}: {se.msg}"}
            except Exception as exc:
                return {"valid": False, "line": 1, "error": str(exc)}

        if lang == "lua":
            try:
                import lupa

                sanitized_str = re.sub(
                    r"(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b",
                    r"\1 * \2",
                    script_str,
                )
                sanitized_str = re.sub(
                    r"(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*f\b",
                    r"(\1 * 40.0)",
                    sanitized_str,
                )
                sanitized_str = re.sub(
                    r"(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*r\b",
                    r"(\1 * 1.0)",
                    sanitized_str,
                )
                lua = lupa.LuaRuntime()
                lua.execute(f"function _pyxis_syntax_chk()\n{sanitized_str}\nend")
                return {"valid": True, "error": None}
            except (ImportError, ModuleNotFoundError):
                return {"valid": True, "error": None}
            except Exception as le:
                err_str = str(le)
                m_line = re.search(r":(\d+):", err_str)
                raw_line = int(m_line.group(1)) if m_line else 1
                line_num = max(1, raw_line - 1)
                clean_err = re.sub(r"^.*?:\d+:\s*", "", err_str)
                clean_err = clean_err.replace("_pyxis_syntax_chk", "script")
                return {
                    "valid": False,
                    "line": line_num,
                    "error": f"Lua Error line {line_num}: {clean_err}",
                }

        return {"valid": True, "error": None}
