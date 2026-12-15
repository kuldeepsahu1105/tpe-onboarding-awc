# Qbeast on Anywhere Cloud

This reference is based on the supplied Qbeast Engine `1.4.0-rc.10` package.
It is **not ready to deploy or publish**: registry locations and the example
EngineInstance use placeholders. Obtain real artifact locations privately and
check compatibility with the target cluster before use.

Metering is disabled with `spec.metering.enabled: false`, as in the
user-reported working deployment. This setting applies only to Qbeast.
The separate chart usage reporting is also disabled; its endpoint is a reserved
placeholder. No license key is included.

## What is included

- `engine.yaml`: Qbeast Engine with a required `harmonyCatalog` reference.
- `blueprint.yaml`: Qbeast plus reuse-only UDF and Harmony slots.
- `capabilities.yaml` and `role.yaml`: capability and RBAC definitions.
- `chartcatalog.yaml`, `imagecatalog.yaml`, `charts.yaml`, `mirror.yaml`:
  artifact versions with fictional locations.
- `mirror.sh`, `publish.sh`: guarded mirror and publish scripts.
- `examples/instance.yaml`: illustrative configuration, not a deployable instance.
- `oci-register.config.example.yaml`: registry-registration template.

The Blueprint requires existing UDF `2.0.0-b.254` or later and Harmony
`2.0.0-b.88` or later. These are minimum versions, not proof the required
artifacts are available in your Marketplace catalog. The Qbeast Engine
version is `1.4.0-rc.10`. Verify Console support, existing instance selection,
ref binding, connectivity and permissions on your target platform.

## Prepare a private working copy

1. Copy this directory outside source control.
2. Replace `registry.example.invalid` and `replace-me` in the catalogs,
   `charts.yaml` and `mirror.yaml` with approved private artifact locations.
   Keep both catalogs and the mirror plan in sync. Never commit private
   addresses, credentials or license keys.
3. Configure registry access using your organization's instructions. Keep
   passwords and product license keys in approved secret storage, not YAML.
4. Configure the required Harmony reference and storage for the deployment.
   The provided direct EngineInstance is an example, not a complete binding.

After review, use your private working copy:

```sh
cd /path/to/private/qbeast
DEST_REGISTRY='your-registry.example.invalid' DEST_NAMESPACE='replace-me' ./mirror.sh
REGISTRY='your-registry.example.invalid' NAMESPACE='replace-me' ./publish.sh
# Only after reviewing the target and dry run:
REGISTRY='your-registry.example.invalid' NAMESPACE='replace-me' ./publish.sh --push
```

Replace these example values before running the commands. The scripts reject
the included placeholder locations. Mirroring and publishing
require the respective external tools, registry access and an approved target.
The Engine's catalog and the Blueprint's reusable dependencies must be available
to the target Console. Neither a live registry publish nor a cluster deployment
has been verified for this sanitized reference.
