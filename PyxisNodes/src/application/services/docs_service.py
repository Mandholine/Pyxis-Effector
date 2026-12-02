# -*- coding: utf-8 -*-
"""Documentation indexing, chapter loading, node doc lookup, and image serving."""

import os
import re
import sys
import traceback


class DocsServiceMixin:
    """Documentation indexing, chapter loading, node doc lookup, and image serving."""

    def _get_docs_dir(self, lang=None):
        """Resolves the physical directory containing technical manual documentation chapters.

        Inspects the requested language code ('es' or 'en') and validates folder existence
        within the PyxisNodes distribution package.

        Args:
            lang (str | None): Target ISO language code ('es' for Spanish, 'en' for British English).

        Returns:
            str: Absolute path to the resolved documentation directory.
        """
        try:
            from paths import DOCS_DIR
            root_docs = DOCS_DIR
        except Exception:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            root_docs = os.path.join(base_dir, "..", "docs")
            if not os.path.isdir(root_docs):
                root_docs = os.path.join(base_dir, "docs")
        
        target_lang = str(lang or "es").lower().strip()
        lang_sub = "en" if target_lang.startswith("en") else "es"
        candidate_dir = os.path.join(root_docs, lang_sub)

        if os.path.isdir(candidate_dir):
            return candidate_dir
        if os.path.isdir(root_docs):
            return root_docs
        return base_dir

    def _build_docs_index(self, lang=None, force=False):
        """Scans and indexes technical documentation markdown files into memory.

        Extracts chapter titles, node headers (## X. Node Type), anchors, and cross-references,
        maintaining an ordered table of contents (TOC) and a lookup map keyed by node type.

        Args:
            lang (str | None): Language identifier ('es' or 'en').
            force (bool): If True, bypasses in-memory caching and rebuilds index from disk.

        Returns:
            tuple[list[dict], dict[str, dict]]: A tuple comprising (toc_list, node_lookup_map).
        """
        target_lang = str(lang or "es").lower().strip()
        lang_key = "en" if target_lang.startswith("en") else "es"

        if not hasattr(self, "_cached_docs_tocs") or self._cached_docs_tocs is None:
            self._cached_docs_tocs = {}
            self._cached_node_maps = {}

        if not force and lang_key in self._cached_docs_tocs and lang_key in self._cached_node_maps:
            return self._cached_docs_tocs[lang_key], self._cached_node_maps[lang_key]

        docs_dir = self._get_docs_dir(lang_key)
        toc = []
        node_map = {}

        if not os.path.isdir(docs_dir):
            self._cached_docs_tocs[lang_key] = []
            self._cached_node_maps[lang_key] = {}
            return [], {}

        files = sorted(os.listdir(docs_dir))
        node_pattern = re.compile(r"^##\s+(\d+)\.\s+(?:Nodo|Node)\s+[`\"']?([^`\"'\(\)\n]+)[`\"']?\s*(?:\((.*?)\))?", re.MULTILINE)
        title_pattern = re.compile(r"^#\s+(.+)$", re.MULTILINE)

        for fname in files:
            if not fname.lower().endswith(".md"):
                continue
            fpath = os.path.join(docs_dir, fname)
            if not os.path.isfile(fpath):
                continue

            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception:
                continue

            m_title = title_pattern.search(content)
            chapter_title = m_title.group(1).strip() if m_title else os.path.splitext(fname)[0]

            chapter_nodes = []
            for match in node_pattern.finditer(content):
                num_idx = int(match.group(1))
                canonical_type = match.group(2).strip()
                label = match.group(3).strip() if match.group(3) else ""
                anchor = f"node-{canonical_type.lower().replace('/', '-').replace(' ', '-')}"

                node_entry = {
                    "type": canonical_type,
                    "name": canonical_type.split("/")[-1].strip() if "/" in canonical_type else canonical_type,
                    "index": num_idx,
                    "label": label,
                    "anchor": anchor,
                    "title": f"{num_idx}. {canonical_type}" + (f" ({label})" if label else ""),
                    "file": fname
                }
                chapter_nodes.append(node_entry)
                node_map[canonical_type.lower()] = {
                    **node_entry,
                    "chapter_file": fname,
                    "chapter_title": chapter_title
                }

            # Extracción del número o prefijo de capítulo para ordenación
            m_num = re.match(r"^(\d+)", fname)
            chapter_num = int(m_num.group(1)) if m_num else 999

            toc.append({
                "file": fname,
                "chapter_num": chapter_num,
                "title": chapter_title,
                "node_count": len(chapter_nodes),
                "nodes": chapter_nodes
            })

        toc.sort(key=lambda x: (x["chapter_num"], x["file"]))
        self._cached_docs_tocs[lang_key] = toc
        self._cached_node_maps[lang_key] = node_map
        return toc, node_map

    def get_docs_toc(self, lang=None):
        """Retrieves the complete Table of Contents of the Pyxis technical manual for the GUI.

        Args:
            lang (str | None): Requested language ('es' or 'en').

        Returns:
            dict[str, Any]: Result dictionary containing 'success' and 'toc' chapter list.
        """
        try:
            toc, _ = self._build_docs_index(lang)
            return {"success": True, "toc": toc}
        except Exception as e:
            return {"success": False, "error": str(e), "toc": []}

    def get_doc_chapter(self, filename, lang=None):
        """Reads and returns the complete markdown content of a specific manual chapter.

        Resolves filename variants and provides graceful fallback to Spanish documentation
        if an English chapter translation is not yet available.

        Args:
            filename (str): Name or prefix of the chapter markdown file (e.g. '03 Basics.md').
            lang (str | None): Language identifier ('es' or 'en').

        Returns:
            dict[str, Any]: Result dictionary containing 'success', 'filename', and 'content'.
        """
        try:
            safe_name = os.path.basename(str(filename).strip())
            docs_dir = self._get_docs_dir(lang)
            target_path = os.path.join(docs_dir, safe_name)

            if not os.path.isfile(target_path) and os.path.isdir(docs_dir):
                m_num = re.match(r"^(\d+)", safe_name)
                if m_num:
                    ch_prefix = int(m_num.group(1))
                    for candidate in os.listdir(docs_dir):
                        if candidate.lower().endswith(".md") and re.match(r"^0*" + str(ch_prefix) + r"\b", candidate):
                            target_path = os.path.join(docs_dir, candidate)
                            safe_name = candidate
                            break

            if not os.path.isfile(target_path):
                # Fallback to Spanish directory if not found in requested language
                es_dir = self._get_docs_dir("es")
                target_path = os.path.join(es_dir, safe_name)
                if not os.path.isfile(target_path) and os.path.isdir(es_dir):
                    m_num = re.match(r"^(\d+)", safe_name)
                    if m_num:
                        ch_prefix = int(m_num.group(1))
                        for candidate in os.listdir(es_dir):
                            if candidate.lower().endswith(".md") and re.match(r"^0*" + str(ch_prefix) + r"\b", candidate):
                                target_path = os.path.join(es_dir, candidate)
                                safe_name = candidate
                                break

            if not os.path.isfile(target_path):
                return {"success": False, "error": f"Chapter file '{safe_name}' not found"}

            with open(target_path, "r", encoding="utf-8") as f:
                content = f.read()

            return {
                "success": True,
                "filename": safe_name,
                "content": content
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_node_doc(self, node_type, lang=None):
        """Extracts the contextual documentation section for a single canonical node type.

        Locates the chapter containing the node definition and slices the markdown content
        between the node's `##` header and the subsequent section delimiter.

        Args:
            node_type (str): Canonical node type identifier (e.g. 'Basic/Coordinate System').
            lang (str | None): Target language identifier ('es' or 'en').

        Returns:
            dict[str, Any]: Result payload with 'success', 'found', 'node_type', 'chapter_file',
            'chapter_title', 'section_title', 'anchor', and 'content'.
        """
        try:
            if not node_type or not isinstance(node_type, str):
                return {"success": False, "found": False, "error": "Invalid node_type"}

            canonical_key = node_type.strip().lower()
            _, node_map = self._build_docs_index(lang)

            info = node_map.get(canonical_key)
            if not info:
                # Fallback to Spanish index if not found in requested language
                _, node_map_es = self._build_docs_index("es")
                info = node_map_es.get(canonical_key)

            if not info:
                # Intentar buscar por coincidencia parcial si tiene prefijo
                for k, v in node_map.items():
                    if k.endswith("/" + canonical_key) or canonical_key.endswith("/" + k):
                        info = v
                        break

            if not info:
                return {
                    "success": True,
                    "found": False,
                    "node_type": node_type,
                    "message": f"Documentation for node '{node_type}' not found."
                }

            chapter_file = info["chapter_file"]
            docs_dir = self._get_docs_dir(lang)
            target_path = os.path.join(docs_dir, chapter_file)
            if not os.path.isfile(target_path):
                target_path = os.path.join(self._get_docs_dir("es"), chapter_file)

            with open(target_path, "r", encoding="utf-8") as f:
                full_content = f.read()

            # Extraer la sección del nodo desde su encabezado ## hasta el siguiente ## o fin de archivo
            pattern = re.compile(
                r"(^##\s+\d+\.\s+(?:Nodo|Node)\s+[`\"']?" + re.escape(info["type"]) + r"[`\"']?.*?)(?=\n---\s*\n##\s+|\n##\s+|\Z)",
                re.MULTILINE | re.DOTALL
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
                "content": section_content
            }
        except Exception as e:
            return {"success": False, "found": False, "error": str(e)}

    def get_doc_image(self, name):
        """Locates and encodes a documentation asset image into a base64 Data URL.

        Searches within language-specific and root documentation `img/` directories.

        Args:
            name (str): Image filename (e.g. 'diagram_nodes.png').

        Returns:
            dict[str, Any]: Result dictionary with 'success' and base64 'data_url'.
        """
        try:
            try:
                from paths import DOCS_DIR
                root_docs = DOCS_DIR
            except Exception:
                base_dir = os.path.dirname(os.path.abspath(__file__))
                root_docs = os.path.join(base_dir, "..", "docs")
                if not os.path.isdir(root_docs):
                    root_docs = os.path.join(base_dir, "docs")

            safe_name = os.path.basename(str(name).strip())
            
            candidates = [
                os.path.join(root_docs, "img", safe_name),
                os.path.join(root_docs, "es", "img", safe_name),
                os.path.join(root_docs, "en", "img", safe_name),
                os.path.join(root_docs, safe_name)
            ]
            img_path = None
            for c in candidates:
                if os.path.isfile(c):
                    img_path = c
                    break

            if img_path and os.path.isfile(img_path):
                import base64
                with open(img_path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("utf-8")
                ext = os.path.splitext(img_path)[1].lower().replace(".", "")
                mime = "image/png" if ext == "png" else f"image/{ext}"
                return {"success": True, "data_url": f"data:{mime};base64,{b64}"}
            return {"success": False, "error": f"Image '{safe_name}' not found"}
        except Exception as e:
            return {"success": False, "error": str(e)}

