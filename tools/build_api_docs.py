#!/usr/bin/env python3
"""Write PyxisNodes/docs/FLASK_API.md from the same spec the application serves at /openapi.json.

Usage:
    python tools/build_api_docs.py
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "PyxisNodes" / "src"))

from api.openapi import RISKS, build_spec  # noqa: E402
from version import PYXIS_VERSION  # noqa: E402

OUTPUT = REPO_ROOT / "PyxisNodes" / "docs" / "FLASK_API.md"


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _type(schema: dict) -> str:
    kind = schema.get("type", "cualquiera")
    if kind == "array" and schema["items"]:
        kind = f"array[{_type(schema['items'])}]"
    return f"{kind} o null" if schema.get("nullable") else kind


def _fields(schema: dict) -> list:
    """Table of an object schema, or one line for a scalar or array body."""
    if schema.get("type") != "object":
        return [f"`{_type(schema)}`: {schema.get('description', '')}", ""]
    rows = list(schema.get("properties", {}).items())
    if "additionalProperties" in schema:
        rows.append(("<clave>", schema["additionalProperties"]))
    required = schema.get("required", [])
    lines = ["| Campo | Tipo | Obligatorio | Descripción |", "|---|---|---|---|"]
    for name, field in rows:
        lines.append(
            f"| `{name}` | {_cell(_type(field))} | {'sí' if name in required else 'no'} "
            f"| {_cell(field.get('description', ''))} |"
        )
    return [*lines, ""]


def _example(value) -> list:
    return ["```json", json.dumps(value, ensure_ascii=False, indent=2), "```", ""]


def render() -> str:
    spec = build_spec()
    operations = [(m.upper(), path, op) for path, ops in spec["paths"].items() for m, op in ops.items()]
    lines = [
        "<!-- Generado por tools/build_api_docs.py: no editar a mano. -->",
        "",
        "# API Flask de Pyxis Effector",
        "",
        "Con la aplicación abierta, el mismo contenido se puede probar en `http://127.0.0.1:5000/docs`.",
        "",
        spec["info"]["description"],
        "## Avisos ⚠",
        "",
        *[f"- {text}." for text in RISKS.values()],
        "",
    ]
    for tag in spec["tags"]:
        lines += [f"## {tag['name']}", "", tag["description"], ""]
        for method, path, op in operations:
            if op["tags"] != [tag["name"]]:
                continue
            lines += [f"### `{method} {path}`", "", f"**{op['summary']}**", "", op["description"], ""]
            if "parameters" in op:
                lines += ["**Parámetros**", "", "| Nombre | En | Tipo | Obligatorio | Descripción |",
                          "|---|---|---|---|---|"]
                for p in op["parameters"]:
                    lines.append(
                        f"| `{p['name']}` | {p['in']} | {_type(p['schema'])} | {'sí' if p['required'] else 'no'} "
                        f"| {_cell(p['description'])} |"
                    )
                lines.append("")
            if "requestBody" in op:
                body = op["requestBody"]
                content = body["content"]["application/json"]
                lines += [f"**Cuerpo** ({'obligatorio' if body['required'] else 'opcional'})", ""]
                lines += _fields(content["schema"]) + _example(content["example"])
            (content_type, ok), = op["responses"]["200"]["content"].items()
            lines += [f"**Respuesta 200** (`{content_type}`)", ""]
            lines += _fields(ok["schema"])
            if content_type == "text/event-stream":
                lines += ["```text", ok["example"].rstrip(), "```", ""]
            else:
                lines += _example(ok["example"])
            lines += ["**Errores:** " + " · ".join(
                f"{code}: {resp['description']}" for code, resp in op["responses"].items() if code != "200"
            ), ""]
    # A version bump alone must not leave the file out of date.
    return "\n".join(lines).replace(PYXIS_VERSION, "X.Y.Z")


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Escrito {OUTPUT.relative_to(REPO_ROOT)}")
