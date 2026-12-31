"""Load selected, attributable reference evidence; matching anchors is not verification of a claim."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def catalog(root=ROOT):
    path = root / "config/source-catalog.json"
    data = json.loads(path.read_bytes())
    require(data.get("schema_version") == 1, "Unknown source catalog version")
    return data, path


def bound_path(root, name):
    path = (root / name).resolve()
    require(root.resolve() in path.parents, "Bundled resource escapes the skill directory")
    return path


def checked_bytes(path, sha256):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha256, "Reference digest changed: " + str(path))
    return raw


def prepare_methods(text, profile, root=ROOT):
    """Inject bounded local guidance, never candidate-claim evidence or network reads."""
    data, index = catalog(root)
    registry = data.get("review_methods")
    require(isinstance(registry, dict) and {"tense-consistency", "reader-outcomes", "chinese-grammar"} <= set(registry),
            "Required review method registration is missing")
    methods, paths = [], []
    for key, method in registry.items():
        require(isinstance(method, dict) and isinstance(method.get("profiles"), list)
                and method.get("language") in {"any", "english_prose", "han"}, "Invalid review method scope")
        if profile not in method["profiles"]:
            continue
        if method["language"] == "english_prose" and not re.search(r"\b[A-Za-z]+(?:['’-][A-Za-z]+)?(?:[ \t]+[A-Za-z]+(?:['’-][A-Za-z]+)?)+\b", text):
            continue
        if method["language"] == "han" and not re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]", text):
            continue
        basis = data["sources"].get(method.get("basis_source"))
        require(isinstance(basis, dict), "Review method basis is missing")
        path = bound_path(root, method["path"])
        content = checked_bytes(path, method["sha256"]).decode("utf-8")
        require(content.strip() and isinstance(method.get("metric_ids"), list) and method["metric_ids"],
                "Review method needs content and existing metric bindings")
        methods.append({"id": key, "text": content, "sha256": method["sha256"],
                        "metric_ids": method["metric_ids"], "basis_source": method["basis_source"],
                        "basis_url": basis["url"], "role": "method_guidance_not_claim_evidence"})
        paths.append(path)
    return methods, [index, *paths] if methods else []


def hanzi(spec, root=ROOT):
    data, index = catalog(root)
    selected = spec.get("builtin")
    limits = {"tgh-2013-level1": 3500, "tgh-2013-general": 6500, "tgh-2013-all": 8105}
    require(selected in limits, "Select an explicit TGH character scope")
    require(set(spec) <= {"builtin", "audience", "permission_basis"}, "Do not override a bundled table's edition or digest")
    for field in ("audience", "permission_basis"):
        require(isinstance(spec.get(field), str) and spec[field].strip(), "Declare character-list " + field)
    resource = data["hanzi"]
    path = bound_path(root, resource["path"])
    raw = checked_bytes(path, resource["sha256"])
    lines = raw.decode("utf-8").splitlines()
    require(len(lines) == 8105, "The bundled TGH table is incomplete")
    values = []
    for number, line in enumerate(lines, 1):
        fields = line.split("\t")
        require(len(fields) == 2 and fields[0] == "%04d" % number and
                re.fullmatch(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0003134f]", fields[1]),
                "TGH rows need a continuous number and one Han character")
        values.append(fields[1])
    require(len(set(values)) == 8105, "The TGH table contains duplicate characters")
    provenance = bound_path(root, resource["provenance"])
    receipt = json.loads(checked_bytes(provenance, resource["provenance_sha256"]))
    require(receipt["table_sha256"] == resource["sha256"] and receipt["entry_count"] == 8105
            and receipt["level_counts"] == [3500, 3000, 1605] and receipt["standard_edition"] == "2013"
            and receipt["property"] == "kTGH", "TGH provenance does not match the table")
    limit = limits[selected]
    result = {"version": "TGH 2013:1-%d; Unicode Unihan %s kTGH" % (limit, receipt["unicode_version"]),
              "entries": values[:limit], "source": resource["original_url"],
              "attribution": "通用规范汉字表2013；机器映射来自Unicode Unihan，保留Unicode许可",
              "reference_mode": "numbered_character_list", "entry_count": limit,
              "machine_source": receipt["source"], "standard_edition": "2013"}
    return result, [path, provenance, index]


def prepare(selections, base, root=ROOT):
    require(isinstance(selections, list), "References must be an explicit selection list")
    if not selections:
        return [], [], []
    data, index = catalog(root)
    spec = importlib.util.spec_from_file_location("reference_source_quality", root / "scripts/source_quality.py")
    quality = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quality)
    paths, records, bound = [], [], [index]
    seen = set()
    for selection in selections:
        require(isinstance(selection, dict) and set(selection) <= {"id", "path", "sha256", "source_url", "permission_basis"}, "Unknown reference selection field")
        key = selection.get("id")
        require(key in data["sources"] and key not in seen, "Unknown or duplicate reference source")
        seen.add(key)
        reference = data["sources"][key]
        record = {"resource": key, "resource_type": "reference", "source_url": reference["url"],
                  "source_role": reference["role"],
                  "supports": reference["supports"], "does_not_establish": reference["does_not_establish"],
                  "replacement_for": reference.get("replacement_for", [])}
        try:
            require(isinstance(selection.get("permission_basis"), str) and selection["permission_basis"].strip(), "Declare reference permission basis")
            custom = "path" in selection
            if custom:
                require(selection.get("source_url") == reference["url"], "Replacement evidence must retain its actual source URL")
                require(isinstance(selection.get("sha256"), str), "Provide the observed source-text digest")
                path = (base / selection["path"]).resolve()
                sha256 = selection["sha256"]
                mode = "provided_text_not_full_document_certification"
            else:
                require(set(selection) <= {"id", "permission_basis"}, "Local source fields require an explicit path")
                require("note_path" in reference, "This source is only located; provide a native-tool extraction first")
                path = bound_path(root, reference["note_path"])
                sha256 = reference["note_sha256"]
                mode = "verified_excerpt_not_full_document"
            raw = checked_bytes(path, sha256)
            text, observation = quality.extract(raw)
            require(raw.decode("utf-8-sig") == text, "Supply extracted UTF-8 text, not HTML or a binary document")
            require(observation["usable"], observation["reason"])
            require(all(anchor in text for anchor in reference["anchors"]), "Source identity, edition or necessary passage is missing")
            record.update(status="ready", evidence_mode=mode, sha256=sha256, path=str(path),
                          permission_basis=selection["permission_basis"], semantic_support="requires_claim_by_claim_review")
            paths.append(path)
        except (OSError, ValueError, UnicodeError) as error:
            record.update(status="unavailable", reason=str(error), action="补所需原文段落或明确选择独立替代依据；保留真实归属，不伪造全文已核")
        records.append(record)
    return paths, records, bound
