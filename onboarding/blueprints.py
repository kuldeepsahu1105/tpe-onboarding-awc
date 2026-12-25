"""Build current marketplace Blueprints without assuming runtime bindings."""

from __future__ import annotations

import copy
from typing import Any


def node_group(manifest: dict[str, Any]) -> dict[str, Any]:
    cluster = manifest["cluster"]
    bp = manifest["blueprint"]
    return {
        "id": bp["nodeGroupId"],
        "category": "worker",
        "displayName": bp["nodeGroupDisplayName"],
        "nodeCount": {
            "default": cluster["workerCountDefault"],
            "minimum": cluster["workerCountMinimum"],
        },
        "resources": {
            "minimum": {
                "cpu": str(cluster["minCpu"]),
                "memory": str(cluster["minMemory"]),
                "hasGPU": bool(cluster["hasGPU"]),
            },
            "hint": (
                f"Recommended: {cluster['recommendedCpu']} CPU and "
                f"{cluster['recommendedMemory']} memory per node."
            ),
        },
        "storage": {
            "disk": {
                "default": str(cluster["diskDefault"]),
                "minimum": str(cluster["diskMinimum"]),
            }
        },
    }


def add_instance(instances: list[dict], name: str, engine: str, version: str,
                 reuse_only: bool | None = None) -> None:
    if not name or not engine or not version:
        raise ValueError("Blueprint instances require name, engine and minimumVersion")
    if reuse_only is not None and not isinstance(reuse_only, bool):
        raise ValueError(f"Instance {name} reuseOnly must be a boolean")
    entry = {"name": name, "engine": engine, "minimumVersion": str(version)}
    if reuse_only is not None:
        entry["reuseOnly"] = reuse_only
    for existing in instances:
        if existing["name"] == name:
            if (existing["engine"] != engine or existing["minimumVersion"] != str(version)
                    or existing.get("reuseOnly", False) != bool(reuse_only)):
                raise ValueError(f"Conflicting Blueprint instance: {name}")
            if reuse_only is not None:
                existing["reuseOnly"] = reuse_only
            return
    instances.append(entry)


def add_explicit_dependencies(instances: list[dict], manifest: dict) -> None:
    for dep in manifest["dependencies"]["entries"]:
        if not dep.get("includeInBlueprint"):
            continue
        if dep["type"] == "auto":
            raise ValueError(f"Auto dependency {dep['name']} cannot be a Blueprint instance")
        if not dep.get("_instanceExplicit") or not dep.get("minimumVersion"):
            raise ValueError(
                f"Dependency {dep['name']} needs an explicit instance and minimumVersion "
                "when includeInBlueprint is true"
            )
        add_instance(instances, dep["instance"], dep["engine"], str(dep["minimumVersion"]),
                     dep.get("reuseOnly"))


def current_blueprint(
    *, name: str, owner: str, display_name: str, description: str,
    outcome: str, instances: list[dict], groups: list[dict], api_version: str,
    hardware_tiers: list[dict] | None = None, ui: dict | None = None,
) -> dict:
    if not instances:
        raise ValueError("Blueprint must contain at least one instance")
    seen_instances: set[str] = set()
    for instance in instances:
        if not isinstance(instance, dict) or not all(instance.get(k) for k in ("name", "engine", "minimumVersion")):
            raise ValueError("Blueprint instances require name, engine and minimumVersion")
        if instance["name"] in seen_instances:
            raise ValueError(f"Duplicate Blueprint instance: {instance['name']}")
        if "reuseOnly" in instance and not isinstance(instance["reuseOnly"], bool):
            raise ValueError(f"Instance {instance['name']} reuseOnly must be a boolean")
        seen_instances.add(instance["name"])
    tiers = copy.deepcopy(hardware_tiers) if hardware_tiers is not None else [
        {"name": "default", "cluster": {"nodeGroups": groups}}
    ]
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("Current Blueprint requires at least one hardware tier")
    names: set[str] = set()
    instance_names = {instance["name"] for instance in instances}
    for tier in tiers:
        if not isinstance(tier, dict) or not isinstance(tier.get("name"), str) or not tier["name"]:
            raise ValueError("Each hardware tier requires a name")
        if tier["name"] in names:
            raise ValueError(f"Duplicate Blueprint hardware tier: {tier['name']}")
        names.add(tier["name"])
        cluster = tier.get("cluster")
        node_groups = cluster.get("nodeGroups") if isinstance(cluster, dict) else None
        if not isinstance(node_groups, list) or not node_groups:
            raise ValueError(f"Hardware tier {tier['name']} requires node groups")
        group_ids: set[str] = set()
        for group in node_groups:
            if not isinstance(group, dict) or not isinstance(group.get("id"), str) or not group["id"]:
                raise ValueError("Each Blueprint node group requires an id")
            if group["id"] in group_ids:
                raise ValueError("Blueprint node group IDs must be unique within a tier")
            group_ids.add(group["id"])
            exclusive = group.get("exclusiveFor", [])
            if not isinstance(exclusive, list) or not all(isinstance(item, str) and item for item in exclusive):
                raise ValueError(f"Node group {group['id']} exclusiveFor must be a list of instance names")
            unknown = set(exclusive) - instance_names
            if unknown:
                raise ValueError(f"Node group {group['id']} references unknown Blueprint instances: {', '.join(sorted(unknown))}")
    if ui is not None and not isinstance(ui, dict):
        raise ValueError("blueprint.ui must be a mapping")
    return {
        "apiVersion": api_version,
        "kind": "Blueprint",
        "metadata": {"name": name},
        "spec": {
            "owner": owner,
            "description": description,
            "outcome": outcome,
            "instances": instances,
            "hardwareTiers": tiers,
            "ui": {"displayName": display_name, **(ui or {})},
        },
    }


def single_blueprint(manifest: dict) -> dict:
    bp = manifest["blueprint"]
    engine = manifest["engine"]
    instances: list[dict] = []
    add_explicit_dependencies(instances, manifest)
    add_instance(instances, bp["instanceName"], engine["name"], str(bp["minimumVersion"]),
                 bp.get("reuseOnly"))
    return current_blueprint(
        name=bp["name"], owner=manifest["partner"]["owner"],
        display_name=engine["displayName"], description=bp["description"],
        outcome=bp["outcome"], instances=instances, groups=[node_group(manifest)],
        api_version=manifest["apiVersion"], hardware_tiers=bp.get("hardwareTiers"),
        ui=bp.get("ui"),
    )
