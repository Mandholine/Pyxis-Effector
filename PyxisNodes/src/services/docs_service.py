"""Integrated technical manual indexing, chapter reading, and image lookup service."""

import base64
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from infrastructure.paths import DOCS_DIR, SRC_DIR


class DocsService:
    """Service indexing and serving localized markdown manual chapters and assets."""

    def __init__(
        self,
        docs_root_dir: str = DOCS_DIR,
        docs_dir_provider: Optional[Callable[[Optional[str]], str]] = None,
    ) -> None:
        """Initialize the documentation service with optional directory overrides."""
        self._docs_root_dir = docs_root_dir
        self._docs_dir_provider = docs_dir_provider
        self._cached_docs_tocs: Dict[str, List[Dict[str, Any]]] = {}
        self._cached_node_maps: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def _resolve_root_docs(self) -> str:
        """Return the base docs directory path."""
        if self._docs_root_dir and os.path.isdir(self._docs_root_dir):
            return self._docs_root_dir
        fallback = os.path.join(SRC_DIR, "docs")
        return fallback if os.path.isdir(fallback) else SRC_DIR

    def _get_docs_dir(self, lang: Optional[str] = None) -> str:
        """Resolve the directory containing markdown chapters for the target language."""
        if self._docs_dir_provider is not None:
            return self._docs_dir_provider(lang)
        root_docs = self._resolve_root_docs()
        target_lang = str(lang or "es").lower().strip()
        lang_sub = "en" if target_lang.startswith("en") else "es"
        candidate_dir = os.path.join(root_docs, lang_sub)
        if os.path.isdir(candidate_dir):
            return candidate_dir
        if os.path.isdir(root_docs):
            return root_docs
        return SRC_DIR

    def _build_docs_index(
        self,
        lang: Optional[str] = None,
        force: bool = False,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
        """Scan and index documentation chapters and node sections into memory."""
        target_lang = str(lang or "es").lower().strip()
        lang_key = "en" if target_lang.startswith("en") else "es"

        if not force and lang_key in self._cached_docs_tocs and lang_key in self._cached_node_maps:
            return self._cached_docs_tocs[lang_key], self._cached_node_maps[lang_key]

        docs_dir = self._get_docs_dir(lang_key)
        toc: List[Dict[str, Any]] = []
        node_map: Dict[str, Dict[str, Any]] = {}

        if not os.path.isdir(docs_dir):
            self._cached_docs_tocs[lang_key] = []
            self._cached_node_maps[lang_key] = {}
            return [], {}

        files = sorted(os.listdir(docs_dir))
        node_pattern = re.compile(
            r"^##\s+(\d+)\.\s+(?:Nodo|Node)\s+[`\"']?([^`\"'\(\)\n]+)[`\"']?\s*(?:\((.*?)\))?",
            re.MULTILINE,
        )
        title_pattern = re.compile(r"^#\s+(.+)$", re.MULTILINE)

        def _clean_search_text(md_text: str) -> str:
            """Strip Markdown syntax into compact plain text for client-side body search."""
            text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md_text)
            text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
            text = re.sub(r"```[\s\S]*?```", " ", text)
            text = re.sub(r"[#*_`>|~]+", " ", text)
            text = re.sub(r"\s+", " ", text)
            return text.strip()

        for fname in files:
            if not fname.lower().endswith(".md"):
                continue
            fpath = os.path.join(docs_dir, fname)
            if not os.path.isfile(fpath):
                continue

            try:
                with open(fpath, "r", encoding="utf-8-sig") as handle:
                    content = handle.read().lstrip("\ufeff")
            except Exception:
                continue

            m_title = title_pattern.search(content)
            chapter_title = m_title.group(1).strip() if m_title else os.path.splitext(fname)[0]

            matches = list(node_pattern.finditer(content))
            chapter_nodes: List[Dict[str, Any]] = []
            for idx_m, match in enumerate(matches):
                num_idx = int(match.group(1))
                canonical_type = match.group(2).strip()
                label = match.group(3).strip() if match.group(3) else ""
                anchor = f"node-{canonical_type.lower().replace('/', '-').replace(' ', '-')}"
                section_start = match.start()
                section_end = matches[idx_m + 1].start() if idx_m + 1 < len(matches) else len(content)
                node_search_text = _clean_search_text(content[section_start:section_end])

                node_entry = {
                    "type": canonical_type,
                    "name": canonical_type.split("/")[-1].strip()
                    if "/" in canonical_type
                    else canonical_type,
                    "index": num_idx,
                    "label": label,
                    "anchor": anchor,
                    "title": f"{num_idx}. {canonical_type}" + (f" ({label})" if label else ""),
                    "file": fname,
                    "search_text": node_search_text,
                }
                chapter_nodes.append(node_entry)
                node_map[canonical_type.lower()] = {
                    **{k: v for k, v in node_entry.items() if k != "search_text"},
                    "chapter_file": fname,
                    "chapter_title": chapter_title,
                }

            m_num = re.match(r"^(\d+)", fname)
            chapter_num = int(m_num.group(1)) if m_num else 999

            toc.append(
                {
                    "file": fname,
                    "chapter_num": chapter_num,
                    "title": chapter_title,
                    "node_count": len(chapter_nodes),
                    "nodes": chapter_nodes,
                    "search_text": _clean_search_text(content),
                }
            )

        toc.sort(key=lambda item: (item["chapter_num"], item["file"]))
        self._cached_docs_tocs[lang_key] = toc
        self._cached_node_maps[lang_key] = node_map
        return toc, node_map

    def get_docs_toc(self, lang: Optional[str] = None) -> Dict[str, Any]:
        """Return the Table of Contents of the manual for the requested language."""
        try:
            toc, _ = self._build_docs_index(lang)
            return {"success": True, "toc": toc}
        except Exception as exc:
            return {"success": False, "error": str(exc), "toc": []}

    def get_doc_chapter(self, filename: str, lang: Optional[str] = None) -> Dict[str, Any]:
        """Read and return the markdown content of a manual chapter."""
        try:
            safe_name = os.path.basename(str(filename).strip())
            docs_dir = self._get_docs_dir(lang)
            target_path = os.path.join(docs_dir, safe_name)

            if not os.path.isfile(target_path) and os.path.isdir(docs_dir):
                m_num = re.match(r"^(\d+)", safe_name)
                if m_num:
                    ch_prefix = int(m_num.group(1))
                    for candidate in os.listdir(docs_dir):
                        if candidate.lower().endswith(".md") and re.match(
                            r"^0*" + str(ch_prefix) + r"\b", candidate
                        ):
                            target_path = os.path.join(docs_dir, candidate)
                            safe_name = candidate
                            break

            if not os.path.isfile(target_path):
                es_dir = self._get_docs_dir("es")
                target_path = os.path.join(es_dir, safe_name)
                if not os.path.isfile(target_path) and os.path.isdir(es_dir):
                    m_num = re.match(r"^(\d+)", safe_name)
                    if m_num:
                        ch_prefix = int(m_num.group(1))
                        for candidate in os.listdir(es_dir):
                            if candidate.lower().endswith(".md") and re.match(
                                r"^0*" + str(ch_prefix) + r"\b", candidate
                            ):
                                target_path = os.path.join(es_dir, candidate)
                                safe_name = candidate
                                break

            if not os.path.isfile(target_path):
                return {"success": False, "error": f"Chapter file '{safe_name}' not found"}

            with open(target_path, "r", encoding="utf-8-sig") as handle:
                content = handle.read().lstrip("\ufeff")

            return {
                "success": True,
                "filename": safe_name,
                "content": content,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def get_node_doc(self, node_type: str, lang: Optional[str] = None) -> Dict[str, Any]:
        """Extract the documentation section for a canonical node type."""
        try:
            if not node_type or not isinstance(node_type, str):
                return {"success": False, "found": False, "error": "Invalid node_type"}

            canonical_key = node_type.strip().lower()
            _, node_map = self._build_docs_index(lang)

            info = node_map.get(canonical_key)
            if not info:
                _, node_map_es = self._build_docs_index("es")
                info = node_map_es.get(canonical_key)

            if not info:
                for key, val in node_map.items():
                    if key.endswith("/" + canonical_key) or canonical_key.endswith("/" + key):
                        info = val
                        break

            if not info:
                return {
                    "success": True,
                    "found": False,
                    "node_type": node_type,
                    "message": f"Documentation for node '{node_type}' not found.",
                }

            chapter_file = info["chapter_file"]
            docs_dir = self._get_docs_dir(lang)
            target_path = os.path.join(docs_dir, chapter_file)
            if not os.path.isfile(target_path):
                target_path = os.path.join(self._get_docs_dir("es"), chapter_file)

            with open(target_path, "r", encoding="utf-8-sig") as handle:
                full_content = handle.read().lstrip("\ufeff")

            pattern = re.compile(
                r"(^##\s+\d+\.\s+(?:Nodo|Node)\s+[`\"']?"
                + re.escape(info["type"])
                + r"[`\"']?.*?)(?=\n---\s*\n##\s+|\n##\s+|\Z)",
                re.MULTILINE | re.DOTALL,
            )
            match = pattern.search(full_content)
            section_content = match.group(1).strip() if match else ""

            return {
                "success": True,
                "found": True,
                "node_type": info["type"],
                "chapter_file": chapter_file,
                "chapter_title": info.get("chapter_title", ""),
                "section_title": info.get("title", ""),
                "anchor": info.get("anchor", ""),
                "content": section_content,
            }
        except Exception as exc:
            return {"success": False, "found": False, "error": str(exc)}

    def get_doc_image(self, name: str) -> Dict[str, Any]:
        """Locate and encode a manual image asset as a base64 data URL."""
        try:
            root_docs = self._resolve_root_docs()
            safe_name = os.path.basename(str(name).strip())

            candidates = [
                os.path.join(root_docs, "img", safe_name),
                os.path.join(root_docs, "es", "img", safe_name),
                os.path.join(root_docs, "en", "img", safe_name),
                os.path.join(root_docs, safe_name),
            ]
            img_path = None
            for candidate in candidates:
                if os.path.isfile(candidate):
                    img_path = candidate
                    break

            if img_path and os.path.isfile(img_path):
                with open(img_path, "rb") as handle:
                    b64 = base64.b64encode(handle.read()).decode("utf-8")
                ext = os.path.splitext(img_path)[1].lower().replace(".", "")
                mime = "image/png" if ext == "png" else f"image/{ext}"
                return {"success": True, "data_url": f"data:{mime};base64,{b64}"}
            return {"success": False, "error": f"Image '{safe_name}' not found"}
        except Exception as exc:
            return {"success": False, "error": str(exc)}
