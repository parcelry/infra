"""Policy checks on the rendered manifests. Run with `make test`."""
import pathlib
import re
import subprocess

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
OVERLAYS = sorted(p.name for p in (ROOT / "k8s" / "overlays").iterdir() if p.is_dir())
WORKLOADS = ("Deployment", "StatefulSet")


def render(path):
    out = subprocess.run(
        ["kubectl", "kustomize", str(path)], check=True, capture_output=True, text=True
    ).stdout
    return [doc for doc in yaml.safe_load_all(out) if doc]


@pytest.fixture(scope="module", params=OVERLAYS)
def overlay(request):
    return request.param, render(ROOT / "k8s" / "overlays" / request.param)


@pytest.fixture(scope="module")
def gke():
    return render(ROOT / "k8s" / "overlays" / "gke")


def containers(doc, init=True):
    spec = doc["spec"]["template"]["spec"]
    return spec.get("containers", []) + (spec.get("initContainers", []) if init else [])


def secret_keys():
    script = (ROOT / "scripts" / "gen-secrets.sh").read_text()
    return set(re.findall(r"--from-literal=([A-Z0-9_]+)=", script))


def test_overlay_renders(overlay):
    name, docs = overlay
    kinds = {d["kind"] for d in docs}
    assert {"Deployment", "StatefulSet", "Service", "ConfigMap"} <= kinds, name


def test_single_namespace(overlay):
    name, docs = overlay
    namespaces = {d["metadata"].get("namespace") for d in docs if d["kind"] != "Namespace"}
    assert len(namespaces) == 1 and None not in namespaces, namespaces


def test_config_and_secret_refs_resolve(overlay):
    _, docs = overlay
    config = next(d for d in docs if d["kind"] == "ConfigMap" and d["metadata"]["name"] == "platform-config")
    known_secret = secret_keys()
    for doc in (d for d in docs if d["kind"] in WORKLOADS):
        for c in containers(doc):
            for env in c.get("env", []):
                ref = env.get("valueFrom", {})
                if "configMapKeyRef" in ref:
                    assert ref["configMapKeyRef"]["key"] in config["data"], (doc["metadata"]["name"], env["name"])
                if "secretKeyRef" in ref:
                    assert ref["secretKeyRef"]["key"] in known_secret, (doc["metadata"]["name"], env["name"])


def test_services_select_a_workload(overlay):
    _, docs = overlay
    pod_labels = [d["spec"]["template"]["metadata"]["labels"] for d in docs if d["kind"] in WORKLOADS]
    for svc in (d for d in docs if d["kind"] == "Service"):
        selector = svc["spec"]["selector"]
        assert any(selector.items() <= labels.items() for labels in pod_labels), svc["metadata"]["name"]


def test_http_containers_have_probes_and_requests(overlay):
    _, docs = overlay
    for doc in (d for d in docs if d["kind"] == "Deployment"):
        for c in containers(doc, init=False):
            assert "requests" in c.get("resources", {}), doc["metadata"]["name"]
            if c.get("ports"):
                assert "readinessProbe" in c, doc["metadata"]["name"]


def test_no_plaintext_secrets(overlay):
    _, docs = overlay
    assert not [d for d in docs if d["kind"] == "Secret"]
    for doc in (d for d in docs if d["kind"] in WORKLOADS):
        for c in containers(doc):
            for env in c.get("env", []):
                if re.search(r"PASSWORD|SECRET|TOKEN|API_KEY", env["name"]):
                    assert "valueFrom" in env, (doc["metadata"]["name"], env["name"])


def test_gke_creates_no_cloud_resources(gke):
    for doc in gke:
        assert doc["kind"] not in ("Ingress", "PersistentVolumeClaim", "Gateway"), doc["metadata"]["name"]
        if doc["kind"] == "Service":
            assert doc["spec"].get("type", "ClusterIP") == "ClusterIP", doc["metadata"]["name"]
        if doc["kind"] == "StatefulSet":
            assert not doc["spec"].get("volumeClaimTemplates"), doc["metadata"]["name"]


def test_gke_images_are_pinned(gke):
    for doc in (d for d in gke if d["kind"] in WORKLOADS):
        for c in containers(doc):
            image = c["image"]
            assert ":" in image.rsplit("/", 1)[-1], image
            tag = image.rsplit(":", 1)[-1]
            assert tag not in ("latest", "main"), image
