"""Regenerate the UI reference catalog from the manual experiment data package."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from zipfile import ZipFile


OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/assets/manualReferenceCatalog.json"
CATEGORY_LABELS = {
    "amplifier": "JPA 放大器",
    "readout": "读取",
    "qubit": "量子比特",
    "coupler": "耦合器",
    "crosstalk": "串扰",
}
FIELD_KINDS = {
    "1": "text", "2": "integer", "3": "boolean",
    "4": "number", "5": "select", "6": "list",
}


def reference_fields(rows, experiment_name):
    """Rebuild the source field hierarchy within its own parameter scope."""
    children = defaultdict(list)
    roots = []
    for row in rows:
        if row["parent_id"] == 0 or row["link_param"] == 2:
            roots.append(row)
        else:
            children[row["parent_id"]].append(row)

    reachable = set()

    def build(row):
        reachable.add(row["id"])
        kind = "group" if row["type"] == 1 else FIELD_KINDS[row["field_type"]]
        value = None if kind == "group" else row["field_value"]
        node = {
            "id": row["id"],
            "key": row["field_name"],
            "label": row["name"],
            "kind": kind,
            "defaultValue": value,
        }
        unit = row["field_unit"]
        # The two recorded readout fixtures give their scan step and spans in Hz.
        if not unit and experiment_name in {"ReadoutFreqDip", "ReadoutFreqMulti"} and row["field_name"] in {
            "freq_step", "left_freq_span", "right_freq_span"
        }:
            unit = "Hz"
        if unit:
            node["unit"] = unit
        if kind == "select":
            options = value.split("&")
            node.update(options=options, defaultValue=options[0])
        if row["link_param"] == 2:
            node["conditional"] = True
        descendants = [build(child) for child in children[row["id"]]]
        if descendants:
            node["children"] = descendants
        return node

    fields = [build(root) for root in roots]
    return fields, len(rows) - len(reachable)


def number_order(row):
    return tuple(map(int, row["number"].split(".")))


def build_catalog(package):
    with ZipFile(package) as archive:
        tree = sorted(json.loads(archive.read("catalog_tree.json")), key=number_order)
        records = sorted(json.loads(archive.read("catalog.json")), key=number_order)

    parents = {node["id"]: node for node in tree if node["is_final"] == 1}
    categories = []
    subcategories = []
    for node in parents.values():
        if node["parent_id"] == 0:
            categories.append({"id": node["name"], "label": CATEGORY_LABELS[node["name"]]})
        else:
            subcategories.append({
                "id": node["name"],
                "label": node["description"].strip(),
                "category": parents[node["parent_id"]]["name"],
            })

    experiments = []
    for record in records:
        groups = []
        orphan_count = 0
        for group in record["groups"]:
            fields, orphaned = reference_fields(group["fields"], record["name"])
            groups.append({"id": group["id"], "name": group["name"], "scope": group["type"], "fields": fields})
            orphan_count += orphaned

        parent = parents[record["parent_id"]]
        experiments.append({
            "id": record["id"], "name": record["name"], "number": record["number"],
            "description": record["description"].strip(), "enabled": record["enabled"],
            "category": record["category"], "subcategory": parent["name"],
            "subcategoryLabel": parent["description"].strip(), "groups": groups,
            "unboundFieldCount": len(record["unbound_fields"]), "orphanFieldCount": orphan_count,
        })
    return {"categories": categories, "subcategories": subcategories, "experiments": experiments}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    OUTPUT.write_text(json.dumps(build_catalog(args.package), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
