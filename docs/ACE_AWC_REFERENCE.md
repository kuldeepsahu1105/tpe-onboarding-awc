# ACE and AWC reference

These notes summarize the local `ace-engines` and `awc-core` checkouts reviewed
for this toolkit. Confirm the deployed platform version and published artifacts
before applying them; local source and a running cluster can differ.

## Resources and deployment

- An **Engine** describes configuration, capabilities, dependencies and the
  resources ACE reconciles. A current Marketplace **Blueprint** names Engine
  instances, their minimum versions, hardware tiers and UI metadata.
- A Blueprint can combine engines with different installation methods. An
  engine can use ACE `spec.releases` for Helm charts, `spec.template` for
  Kubernetes manifests, or `spec.operator` with an Operator resource. A chart
  release and explicit template resources can coexist.
- The operator-backed scaffold is generic: real custom-resource fields,
  permissions and health expressions depend on the operator's CRD and chart.
  ACE templates can contain Go expressions evaluated during reconciliation.
- `auto` dependencies are provisioned by ACE as private children. `ref` and
  `optional` dependencies refer to other instances. AWC Console deployment
  resolves references against Blueprint instances by engine name; direct
  EngineInstance deployment requires explicit bindings. Multiple Blueprint
  instances of the same engine can make name-based resolution ambiguous.
- `reuseOnly` is an instance property on the Blueprint, not an Engine
  dependency. In the reviewed AWC implementation, `true` prevents new
  installation if an eligible deployment exists, but permits installation if
  none exists. `false` permits either reuse or new deployment; it does not
  itself choose an existing instance.
- Hardware tiers contain node groups; `exclusiveFor` identifies Blueprint
  instance names assigned to an exclusive pool. Sizing, optional groups and
  reuse need review for the actual workload and cluster.

## Toolkit boundaries

The UI and MCP compose a new Blueprint from engine references and/or partner
engine inputs; they do not nest or deploy source Blueprints. Marketplace
version details expose compatible engine versions, not an authoritative new
Blueprint design: review version floors, dependencies and hardware tiers.
Imported YAML contributes engine choices only.

`./awc validate-rbac` implements an offline snapshot of ACE Hub's RBAC gate.
It is not a live admission check and cannot prove that a Helm chart or operator
has sufficient permissions. Review actual rendered resources, credentials,
chart values and readiness, then validate deployment on the target AWC cluster.
See [RBAC validation](RBAC_VALIDATION.md) and
[advanced input options](ADVANCED_OPTIONS.md).

## Source starting points

- `ace-engines/awc-workspaces/blueprint.yaml` and
  `ace-engines/polaris/blueprint.yaml`: instances and hardware tiers.
- `ace-engines/valkey/engine.yaml`: Engine release and capability patterns.
- `ace-engines/spark/operator.yaml`: Operator installation pattern.
- `awc-core/services/awc-console/internal/ace/hub_deployer.go`: Console
  dependency resolution.
- `awc-core/services/awc-console/internal/existingdeploy/reuse_resolve.go`:
  reuse resolution.
- `awc-core/api/awc-console/openapi.yaml`: Marketplace and deployment API.
