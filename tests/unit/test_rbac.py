from pathlib import Path

import yaml


def test_agent_write_role_is_not_bound_by_default():
    manifest = Path("deploy/k8s-manifests/rbac.yaml")
    resources = list(yaml.safe_load_all(manifest.read_text(encoding="utf-8")))

    assert any(
        resource.get("kind") == "ClusterRole"
        and resource["metadata"]["name"] == "sentinel-write-approved"
        for resource in resources
    )
    assert not any(
        resource.get("kind") == "ClusterRoleBinding"
        and resource["roleRef"]["name"] == "sentinel-write-approved"
        for resource in resources
    )
