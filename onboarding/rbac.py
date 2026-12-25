"""Offline ACE Hub RBAC gate snapshot; see docs/RBAC_VALIDATION.md."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml


_DENIED = {
    "ecosystem.awc.cloudera.com", "projector.awc.cloudera.com",
    "networking.internal.knative.dev", "autoscaling.internal.knative.dev",
    "caching.internal.knative.dev", "kyverno.io", "policies.kyverno.io",
    "reports.kyverno.io", "wgpolicyk8s.io", "apiregistration.k8s.io",
    "certificates.k8s.io", "flowcontrol.apiserver.k8s.io",
    "policy.networking.k8s.io", "crd.projectcalico.org",
}
# group: (resources, allowed verbs or None, namespaced-only)
_CONTROL_EXCEPTIONS = {
    "admissionregistration.k8s.io": ({"mutatingwebhookconfigurations", "validatingwebhookconfigurations"}, None, False),
    "authentication.k8s.io": ({"tokenreviews"}, {"create"}, False),
    "authorization.k8s.io": ({"subjectaccessreviews"}, {"create"}, False),
    "knox.apache.org": ({"knoxdelegationpolicies"}, None, True),
    "security.awc.cloudera.com": ({"authconfigs"}, None, True),
}
_PLATFORM = {
    "apps", "batch", "autoscaling", "policy", "extensions", "networking.k8s.io",
    "storage.k8s.io", "scheduling.k8s.io", "node.k8s.io", "coordination.k8s.io",
    "discovery.k8s.io", "events.k8s.io", "helm.toolkit.fluxcd.io",
    "source.toolkit.fluxcd.io", "kustomize.toolkit.fluxcd.io",
    "notification.toolkit.fluxcd.io", "image.toolkit.fluxcd.io",
    "cert-manager.io", "acme.cert-manager.io", "trust.cert-manager.io",
    "hub.ecosystem.awc.cloudera.com", "extensions.istio.io", "networking.istio.io",
    "telemetry.istio.io", "security.istio.io", "serving.knative.dev",
    "serving.kserve.io", "gateway.networking.x-k8s.io", "gateway.envoyproxy.io",
    "aigateway.envoyproxy.io",
}
_PLATFORM_EXCEPTIONS = {
    "": ({"namespaces", "persistentvolumes"}, None, False),
    "apiextensions.k8s.io": ({"customresourcedefinitions"}, None, False),
    "gateway.networking.k8s.io": (
        {"gatewayclasses", "gatewayclasses/status"},
        {"get", "list", "watch", "create", "update", "patch"}, False,
    ),
}
_NAMESPACED = {
    "": "bindings configmaps endpoints events limitranges persistentvolumeclaims pods podtemplates replicationcontrollers resourcequotas secrets serviceaccounts services",
    "apps": "controllerrevisions daemonsets deployments replicasets statefulsets",
    "autoscaling": "horizontalpodautoscalers",
    "batch": "cronjobs jobs",
    "coordination.k8s.io": "leases leasecandidates",
    "discovery.k8s.io": "endpointslices",
    "events.k8s.io": "events",
    "networking.k8s.io": "ingresses networkpolicies",
    "policy": "poddisruptionbudgets",
    "rbac.authorization.k8s.io": "roles rolebindings",
    "storage.k8s.io": "csistoragecapacities",
    "certificates.k8s.io": "podcertificaterequests",
    "lifecycle.k8s.io": "evictionrequests evictions",
    "scheduling.k8s.io": "compositepodgroups podgroups workloads",
    "authorization.k8s.io": "localsubjectaccessreviews",
    "resource.k8s.io": "resourceclaims resourceclaimtemplates",
    "metrics.k8s.io": "pods",
    "gateway.networking.k8s.io": "gateways httproutes grpcroutes referencegrants tcproutes tlsroutes udproutes backendtlspolicies",
    "gateway.networking.x-k8s.io": "xlistenersets xbackendtrafficpolicies",
    "gateway.envoyproxy.io": "backends backendtrafficpolicies clienttrafficpolicies envoyextensionpolicies envoypatchpolicies envoyproxies httproutefilters securitypolicies",
    "aigateway.envoyproxy.io": "aigatewayroutes aiservicebackends backendsecuritypolicies gatewayconfigs mcproutes quotapolicies",
    "helm.toolkit.fluxcd.io": "helmreleases",
    "source.toolkit.fluxcd.io": "buckets gitrepositories helmcharts helmrepositories ocirepositories",
    "kustomize.toolkit.fluxcd.io": "kustomizations",
    "notification.toolkit.fluxcd.io": "alerts providers receivers",
    "image.toolkit.fluxcd.io": "imagepolicies imagerepositories imageupdateautomations",
    "cert-manager.io": "certificaterequests certificates issuers",
    "acme.cert-manager.io": "challenges orders",
    "networking.istio.io": "destinationrules envoyfilters gateways proxyconfigs serviceentries sidecars virtualservices workloadentries workloadgroups",
    "security.istio.io": "authorizationpolicies peerauthentications requestauthentications",
    "telemetry.istio.io": "telemetries",
    "extensions.istio.io": "wasmplugins",
    "kyverno.io": "cleanuppolicies policies policyexceptions updaterequests",
    "policies.kyverno.io": "namespaceddeletingpolicies namespacedgeneratingpolicies namespacedimagevalidatingpolicies namespacedmutatingpolicies namespacedvalidatingpolicies policyexceptions",
    "reports.kyverno.io": "ephemeralreports",
    "wgpolicyk8s.io": "policyreports",
    "autoscaling.k8s.io": "verticalpodautoscalercheckpoints verticalpodautoscalers",
    "serving.knative.dev": "configurations domainmappings revisions routes services",
    "autoscaling.internal.knative.dev": "metrics podautoscalers",
    "networking.internal.knative.dev": "certificates ingresses serverlessservices",
    "caching.internal.knative.dev": "images",
    "serving.kserve.io": "inferencegraphs inferenceservices llminferenceserviceconfigs llminferenceservices localmodelnamespacecaches servingruntimes trainedmodels",
    "ecosystem.awc.cloudera.com": "engineinstanceexports engineinstances remoteengineinstances",
    "hub.ecosystem.awc.cloudera.com": "blueprintdeployments enginedeployments manifestbundles meshfederations meshmembers remoteclusters",
    "security.awc.cloudera.com": "authconfigs workloaddelegations",
    "storage.awc.cloudera.com": "s3backends s3datasets s3keygrants stsruntimeconfigurations",
    "projector.awc.cloudera.com": "projections",
    "knox.apache.org": "gatewayreloadables knoxdelegationpolicies knoxtopologies knoxtrustedoidcissuers",
}
_NAMESPACED = {group: set(resources.split()) for group, resources in _NAMESPACED.items()}
_WRITES = {"create", "update", "patch", "delete", "deletecollection", "*"}
_ESCALATION_GATES = (
    ("escalate", "rbac.authorization.k8s.io", "roles", False),
    ("escalate", "rbac.authorization.k8s.io", "clusterroles", False),
    ("bind", "rbac.authorization.k8s.io", "roles", False),
    ("bind", "rbac.authorization.k8s.io", "clusterroles", False),
    ("impersonate", "", "serviceaccounts", False),
    ("impersonate", "", "users", False),
    ("impersonate", "", "groups", False),
    ("impersonate", "authentication.k8s.io", "userextras", True),
    ("impersonate", "authentication.k8s.io", "uids", False),
)


def _allows(policy: tuple, resources: list[str], verbs: list[str], cluster: bool) -> bool:
    allowed_resources, allowed_verbs, namespaced_only = policy
    return bool(resources) and not (cluster and namespaced_only) and (
        allowed_verbs is None or all(v.lower() in allowed_verbs for v in verbs)
    ) and all(r.lower() in allowed_resources for r in resources)


def _check_rule(rule: dict[str, Any], cluster: bool, privileged: bool) -> str | None:
    groups, resources, verbs = (rule.get(k) or [] for k in ("apiGroups", "resources", "verbs"))
    for verb in verbs:
        if verb.lower() in {"escalate", "bind", "impersonate"}:
            return f"uses privilege-escalation verb {verb!r}"
        if verb == "*":
            for gate_verb, group, resource, any_key in _ESCALATION_GATES:
                if group not in groups and "*" not in groups:
                    continue
                matches = any(
                    r == "*" or (any_key and (r.startswith(resource + "/") or r.startswith("*/"))
                                 and len(r.split("/", 1)[1]) > 0)
                    or (not any_key and r == resource)
                    for r in resources
                )
                if matches:
                    return f"wildcard verb grants {gate_verb!r} on {resource!r}"
    if "*" in groups:
        return "uses wildcard apiGroups"
    writes = any(v.lower() in _WRITES for v in verbs)
    for group in groups:
        g = group.lower()
        if g in _DENIED or (g in _CONTROL_EXCEPTIONS and not _allows(_CONTROL_EXCEPTIONS[g], resources, verbs, cluster)):
            return f"references control-plane API group {group!r}"
        if not g and writes and "*" in resources:
            return 'writes the core "*" resource'
        if not g and writes and cluster and any(r.lower() == "serviceaccounts/token" for r in resources):
            return 'ClusterRole writes the core "serviceaccounts/token" subresource'
        if cluster and not privileged:
            if writes and (g in _PLATFORM or (g in _PLATFORM_EXCEPTIONS and not _allows(_PLATFORM_EXCEPTIONS[g], resources, verbs, cluster))):
                return f"ClusterRole writes platform-owned API group {group!r} cluster-wide"
            if g in _NAMESPACED and any(r.lower().split("/", 1)[0] in _NAMESPACED[g] | {"*"} for r in resources):
                return f"ClusterRole names a namespace-scoped resource in API group {group!r}"
    return None


def validate_rbac(text: str, *, privileged: bool = False) -> tuple[list[str], int, int]:
    """Return violations and Role/ClusterRole counts; reject malformed input."""
    documents = list(yaml.safe_load_all(text))
    roles: list[dict[str, Any]] = []
    clusters: list[dict[str, Any]] = []
    for doc in documents:
        if doc is None:
            continue
        if not isinstance(doc, dict):
            raise ValueError("each YAML document must be a mapping")
        kind = doc.get("kind")
        if kind not in ("Role", "ClusterRole"):
            continue
        metadata = doc.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict) or not isinstance(metadata.get("name", ""), str):
            raise ValueError(f"{kind}: metadata.name must be a string")
        rules = doc.get("rules")
        if rules is None:
            rules = []
        if not isinstance(rules, list):
            raise ValueError(f"{kind}: rules must be a list")
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict):
                raise ValueError(f"{kind} rule[{index}]: expected a mapping")
            for key in ("apiGroups", "resources", "verbs", "resourceNames", "nonResourceURLs"):
                value = rule.get(key)
                if value is not None and (not isinstance(value, list) or not all(isinstance(item, str) for item in value)):
                    raise ValueError(f"{kind} rule[{index}]: {key} must be a list of strings")
        (clusters if kind == "ClusterRole" else roles).append(doc)
    if not roles and not clusters:
        raise ValueError("no Role or ClusterRole documents found")
    findings = []
    for doc in clusters + roles:
        kind = doc["kind"]
        name = (doc.get("metadata") or {}).get("name", "")
        for index, rule in enumerate(doc.get("rules") or []):
            error = _check_rule(rule, kind == "ClusterRole", privileged)
            if error:
                findings.append(f'{kind} "{name}" rule[{index}] {error}')
    return findings, len(clusters), len(roles)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check ACE engine RBAC offline")
    parser.add_argument("--privileged", action="store_true", help="Use only for an engine approved as privileged by the platform team")
    parser.add_argument("paths", nargs="+", help="role.yaml files to validate")
    args = parser.parse_args(argv)
    failed = parse_error = False
    for name in args.paths:
        try:
            findings, clusters, roles = validate_rbac(Path(name).read_text(), privileged=args.privileged)
        except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
            print(f"ERROR: {name}: {exc}", file=sys.stderr)
            parse_error = True
            continue
        if findings:
            failed = True
            for finding in findings:
                print(f"FAIL: {name}: {finding}", file=sys.stderr)
        else:
            print(f"PASS: {name} ({clusters} ClusterRole, {roles} Role)")
    return 2 if parse_error else 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
