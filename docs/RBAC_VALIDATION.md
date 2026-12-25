# ACE engine RBAC validation

The generated bundle or form-based scaffold is checked against an offline
snapshot of ACE Hub's engine RBAC gate. To check existing files:

```sh
./awc validate-rbac path/to/role.yaml [another/role.yaml ...]
```

Exit codes are 0 for pass, 1 for a violation, and 2 for unreadable or malformed
input. Roles and ClusterRoles in multi-document YAML are checked; bindings are
ignored because ACE Hub supplies its own. Unlike the upstream CLI, an input
without any Role or ClusterRole is rejected.

The optional `--privileged` flag relaxes two ClusterRole checks. Use it only
when the platform team has explicitly approved that engine as privileged;
it does not grant that status. Bundle validation always uses the normal gate.

The policy snapshot follows `services/ace-hub/internal/manifests/rbac_validate.go`
in awc-core at commit `948a77791`. ACE Hub is authoritative and its policy may
change; update this snapshot and its tests when upgrading the target version.
Run the upstream `go run ./cmd/validate-engine-rbac path/to/role.yaml` from
`awc-core/services/ace-hub` against the target release as well.

For Helm, multi-role Helm, operator and native templates, bundle validation
also checks that the namespaced Role covers known resources directly rendered
by the Engine template. It does not inspect the contents of Helm charts, infer
all custom resource scopes, or prove that a chart or operator has sufficient
permissions. Review the rendered chart, CRDs, and service-account permissions
and test installation and reconciliation on the target AWC cluster. A passing
check does not guarantee admission by Kyverno or a working deployment.
The form-based scaffold can opt out of generating RBAC with `rbac.preset: none`;
when it does, supply and validate an appropriate role separately.
