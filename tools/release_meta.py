#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Release metadata for CI: publish decision, approval gate, title and notes.

``plan``  writes ``build``/``publish``/``tag`` to $GITHUB_OUTPUT (needs ``gh``).
``notes`` writes the release title to stdout and the body to ``--out``.
``pr-body`` puts the editable release notes into the dev -> main PR description.

Uses only the Python standard library.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = REPO_ROOT / "PyxisNodes" / "src" / "version.py"


def read_version_field(name: str) -> str:
    match = re.search(rf'^{name}\s*=\s*"([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit(f"Could not find {name} in {VERSION_FILE}")
    return match.group(1)


def has_approval(reviews: list, head_sha: str, merged_at: str) -> bool:
    """True if a person approved exactly ``head_sha`` before the merge and nobody still requests changes."""
    latest = {}
    for review in reviews:
        user = review.get("user") or {}
        # Anyone can review a public repo; only people with a role in it count.
        if user.get("type") == "Bot" or review.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
            continue
        if review.get("state") == "COMMENTED":
            continue
        latest[user.get("login")] = review
    if any(r.get("state") == "CHANGES_REQUESTED" for r in latest.values()):
        return False
    return any(
        r.get("state") == "APPROVED" and r.get("commit_id") == head_sha
        and "" < (r.get("submitted_at") or "") <= merged_at  # same ISO 8601 format on both sides
        for r in latest.values()
    )


def gh_json(path: str):
    """GET a GitHub API path; return None on 404."""
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        if "HTTP 404" in result.stderr:
            return None
        raise SystemExit(f"gh api {path} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def merged_pull(api, repo: str, sha: str):
    """The pull request into main whose merge commit is ``sha``, or None."""
    return next((
        p for p in api(f"repos/{repo}/commits/{sha}/pulls") or []
        if p["base"]["ref"] == "main" and p.get("merged_at") and p.get("merge_commit_sha") == sha
    ), None)


def decide(event: str, ref: str, sha: str, repo: str, version: str, api=gh_json) -> dict:
    """Return ``{build, publish, tag, reason}`` for the current workflow run."""
    plan = {"build": True, "publish": False, "tag": f"v{version}", "reason": "build only"}
    tag_push = event == "push" and ref.startswith("refs/tags/v")
    if not tag_push and (event != "push" or ref != "refs/heads/main"):
        return plan
    if tag_push and ref != f"refs/tags/v{version}":
        raise SystemExit(f"{ref} does not match PYXIS_VERSION; the only tag that can be released is v{version}")

    plan["build"] = False
    if api(f"repos/{repo}/releases/tags/v{version}"):
        plan["reason"] = f"v{version} is already released; bump PYXIS_VERSION to publish a new one"
        return plan
    tag = api(f"repos/{repo}/git/ref/tags/v{version}")
    if tag and tag["object"]["type"] == "tag":  # annotated tag: follow it to the commit
        tag = api(f"repos/{repo}/git/tags/{tag['object']['sha']}")
    if tag and tag["object"]["sha"] != sha:
        raise SystemExit(f"Tag v{version} already exists on another commit; bump PYXIS_VERSION or remove the tag")

    pull = merged_pull(api, repo, sha)
    if not pull:
        plan["reason"] = "commit is not the merge commit of a pull request into main"
        if tag_push:
            raise SystemExit(f"v{version}: {plan['reason']}; not releasing")
        return plan
    head = pull["head"]["sha"]
    if api(f"repos/{repo}/git/commits/{sha}")["tree"]["sha"] != api(f"repos/{repo}/git/commits/{head}")["tree"]["sha"]:
        raise SystemExit(
            f"The merge of PR #{pull['number']} differs from what was reviewed; "
            "sync dev with main and open a new pull request"
        )
    # shortcut: one page of reviews, refused when full; paginate if a PR ever gets that many.
    reviews = api(f"repos/{repo}/pulls/{pull['number']}/reviews?per_page=100")
    if len(reviews) >= 100 or not has_approval(reviews, head, pull["merged_at"]):
        raise SystemExit(
            f"PR #{pull['number']} needs a human approval of its final commit, given before the merge, "
            "and no pending change requests; not releasing"
        )
    plan.update(build=True, publish=True, reason=f"approved PR #{pull['number']} merged")
    return plan


UPDATE_STEPS = {
    "es": """### ¿Cómo actualizar?
1. Descarga el archivo comprimido `.zip` correspondiente a tu sistema operativo y el lanzador `Pyxis_engine.lua`.
2. Descomprime el contenido del zip (`PyxisNodes/`) dentro de tu carpeta `automation/autoload/` y pega allí el lanzador también.
3. Si usas el lanzador `Pyxis_engine.lua` en solitario para descargar con él el zip automáticamente, asegúrate de actualizarlo también en `automation/autoload/`.
4. Abre Aegisub, recarga las automatizaciones y ¡listo para crear!

Como siempre, cualquier duda, sugerencia o reporte de problemas es más que bienvenido en nuestro Discord de la comunidad. ¡Muchas gracias por el apoyo constante y que disfruten de esta actualización!""",
    "en": """### How to Update
1. Download the `.zip` archive for your operating system and the `Pyxis_engine.lua` launcher.
2. Extract the zip contents (`PyxisNodes/`) into your `automation/autoload/` folder and paste the launcher there as well.
3. If you use the standalone `Pyxis_engine.lua` launcher to automatically download the zip with it, make sure to update it in `automation/autoload/` as well.
4. Open Aegisub, rescan your automations, and you're ready to create!

As always, any questions, suggestions, or issue reports are more than welcome on our community Discord. Thank you so much for your continuous support, and enjoy this update!""",
}
HEADINGS = {"es": "Notas de la Versión", "en": "Release Notes"}


def build_notes(tag: str, stage: str, repo: str, root: Path = REPO_ROOT) -> str:
    """Use ``release_notes/<tag>.md`` if written by hand, else compose from the changelogs."""
    manual = root / "release_notes" / f"{tag}.md"
    if manual.is_file():
        return manual.read_text(encoding="utf-8")

    sections = []
    for lang in ("es", "en"):
        changelog = root / f"CHANGELOG_{tag}.{lang}.md"
        if not changelog.is_file():
            continue
        body = re.sub(r"\A\s*# .*\n", "", changelog.read_text(encoding="utf-8")).strip()
        link = f"[Changelogs {tag} {lang.upper()}](https://github.com/{repo}/blob/{tag}/{changelog.name})"
        sections.append(
            f"# Pyxis Effector {tag} ({stage}) {HEADINGS[lang]}\n\n{body}\n\n---\n{UPDATE_STEPS[lang]}\n\n{link}"
        )
    if not sections:
        raise SystemExit(f"Missing release notes: add CHANGELOG_{tag}.es.md / .en.md or release_notes/{tag}.md")
    return "\n\n---\n\n".join(sections) + "\n"


# The section of the dev -> main PR description that becomes the release body.
NOTES_BLOCK = re.compile(r"<!-- notas-release(?: auto=(\w+))? -->(.*?)<!-- /notas-release -->", re.S)
PLACEHOLDER = "<!-- Escribir aquí las notas de la release. -->"


def _digest(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:12]


def pr_notes(body):
    """Release notes written in a PR description, or None if there are none."""
    match = NOTES_BLOCK.search((body or "").replace("\r\n", "\n"))
    text = match.group(2).strip() if match else ""
    return None if text in ("", PLACEHOLDER) else text + "\n"


def sync_body(body: str, generated: str) -> str:
    """Add the notes section, or refresh it as long as nobody has edited it."""
    body = (body or "").replace("\r\n", "\n")
    block = f"<!-- notas-release auto={_digest(generated)} -->\n{generated.strip()}\n<!-- /notas-release -->"
    match = NOTES_BLOCK.search(body)
    if not match:
        return f"{body.rstrip()}\n\n## Notas de la release (editables)\n\n{block}\n"
    if match.group(1) != _digest(match.group(2)):
        return body  # edited by hand
    return body[:match.start()] + block + body[match.end():]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    notes = sub.add_parser("notes")
    notes.add_argument("--tag", required=True)
    notes.add_argument("--out", required=True)
    pr_body = sub.add_parser("pr-body")
    pr_body.add_argument("--tag", required=True)
    pr_body.add_argument("--file", required=True, help="PR description, updated in place")
    args = parser.parse_args()

    if args.command == "plan":
        env = os.environ
        plan = decide(
            env["GITHUB_EVENT_NAME"], env["GITHUB_REF"], env["GITHUB_SHA"],
            env["GITHUB_REPOSITORY"], read_version_field("PYXIS_VERSION"),
        )
        print(f"::notice::{plan['reason']}", file=sys.stderr)
        with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            for key in ("build", "publish"):
                fh.write(f"{key}={str(plan[key]).lower()}\n")
            fh.write(f"tag={plan['tag']}\n")
        return 0

    stage = read_version_field("PYXIS_STAGE")
    repo = os.environ.get("GITHUB_REPOSITORY", "Mandholine/Pyxis-Effector")
    if args.command == "pr-body":
        try:
            generated = build_notes(args.tag, stage, repo)
        except SystemExit:
            generated = PLACEHOLDER
        if len(generated) > 60000:  # GitHub caps a PR description at 65536 characters
            generated = PLACEHOLDER
        path = Path(args.file)
        path.write_text(sync_body(path.read_text(encoding="utf-8"), generated), encoding="utf-8")
        return 0

    sha = os.environ.get("GITHUB_SHA")
    pull = merged_pull(gh_json, repo, sha) if sha else None
    body = pr_notes(pull.get("body")) if pull else None
    Path(args.out).write_text(body or build_notes(args.tag, stage, repo), encoding="utf-8")
    print(f"Pyxis Effector {args.tag} ({stage})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
