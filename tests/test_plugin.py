from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from tutormaintenance.plugin import format_iso_utc, format_retry_after


def _run_tutor(
    tutor_root: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["TUTOR_ROOT"] = str(tutor_root)
    return subprocess.run(
        ["tutor", *args],
        env=env,
        capture_output=True,
        text=True,
        check=check,
    )


class TestRetryAfterFormatting:
    def test_utc_iso_timestamp_formats_as_rfc9110_http_date(self) -> None:
        assert (
            format_retry_after("2026-12-12T14:00:00Z", 3600)
            == "Sat, 12 Dec 2026 14:00:00 GMT"
        )

    def test_timezone_offset_normalizes_to_gmt(self) -> None:
        assert (
            format_retry_after("2026-12-13T01:00:00+11:00", 3600)
            == "Sat, 12 Dec 2026 14:00:00 GMT"
        )

    def test_naive_timestamp_assumes_utc(self) -> None:
        assert (
            format_retry_after("2026-12-12T14:00:00", 3600)
            == "Sat, 12 Dec 2026 14:00:00 GMT"
        )

    def test_datetime_object_from_yaml_formats_as_http_date(self) -> None:
        dt = datetime(2026, 12, 12, 14, 0, 0, tzinfo=timezone.utc)
        assert format_retry_after(dt, 3600) == "Sat, 12 Dec 2026 14:00:00 GMT"
        assert format_iso_utc(dt) == "2026-12-12T14:00:00Z"

    def test_invalid_timestamp_raises_value_error(self) -> None:
        with pytest.raises(ValueError):
            format_retry_after("not-a-timestamp", 3600)

    def test_falls_back_to_delay_seconds_when_timestamp_empty(self) -> None:
        assert format_retry_after("", 1800) == "1800"
        assert format_retry_after("   ", "900") == "900"

    def test_omits_header_when_both_empty_or_zero(self) -> None:
        assert format_retry_after("", 0) == ""
        assert format_retry_after("", "") == ""
        assert format_retry_after("") == ""

    def test_format_iso_utc(self) -> None:
        assert format_iso_utc("") == ""
        assert format_iso_utc("2026-12-13T01:00:00+11:00") == "2026-12-12T14:00:00Z"


class TestTutorIntegration:
    def test_plugin_is_discovered(self, tmp_path: Path) -> None:
        result = _run_tutor(tmp_path, "plugins", "list")
        assert "maintenance" in result.stdout

    def test_enable_renders_templates_and_patches(self, tmp_path: Path) -> None:
        _run_tutor(
            tmp_path,
            "config",
            "save",
            "--set",
            "PLATFORM_NAME=Acme Academy",
        )
        _run_tutor(tmp_path, "plugins", "enable", "maintenance")
        _run_tutor(
            tmp_path,
            "config",
            "save",
            "--set",
            "MAINTENANCE_BACK_ONLINE_AT=2026-12-12T14:00:00Z",
        )

        caddyfile = (
            tmp_path / "env" / "plugins" / "maintenance" / "apps" / "Caddyfile"
        ).read_text(encoding="utf-8")
        assert 'header Retry-After "Sat, 12 Dec 2026 14:00:00 GMT"' in caddyfile
        assert "status 503" in caddyfile
        assert "respond /healthz" in caddyfile

        html = (
            tmp_path / "env" / "plugins" / "maintenance" / "apps" / "index.html"
        ).read_text(encoding="utf-8")
        assert "Scheduled Maintenance - Acme Academy" in html
        assert "Acme Academy is currently offline for scheduled maintenance." in html
        assert '<time datetime="2026-12-12T14:00:00Z">' in html

        deployment = yaml.safe_load(
            (
                tmp_path / "env" / "plugins" / "maintenance" / "k8s" / "deployment.yml"
            ).read_text(encoding="utf-8")
        )
        assert deployment["kind"] == "Deployment"
        assert deployment["metadata"]["name"] == "maintenance"

        override = yaml.safe_load(
            (tmp_path / "env" / "k8s" / "override.yml").read_text(encoding="utf-8")
        )
        assert override["kind"] == "Service"
        assert override["metadata"]["name"] == "caddy"
        assert override["spec"]["selector"]["app.kubernetes.io/name"] == "maintenance"

    def test_fallback_retry_after_and_custom_html_override(
        self, tmp_path: Path
    ) -> None:
        _run_tutor(tmp_path, "plugins", "enable", "maintenance")
        _run_tutor(
            tmp_path,
            "config",
            "save",
            "--set",
            "MAINTENANCE_BACK_ONLINE_AT=",
            "--set",
            "MAINTENANCE_RETRY_AFTER=1800",
            "--set",
            "MAINTENANCE_HTML=<html><body>Custom Offline Page</body></html>",
        )

        caddyfile = (
            tmp_path / "env" / "plugins" / "maintenance" / "apps" / "Caddyfile"
        ).read_text(encoding="utf-8")
        assert 'header Retry-After "1800"' in caddyfile

        html = (
            tmp_path / "env" / "plugins" / "maintenance" / "apps" / "index.html"
        ).read_text(encoding="utf-8")
        assert html.strip() == "<html><body>Custom Offline Page</body></html>"

    @pytest.mark.skipif(
        shutil.which("kubectl") is None,
        reason="kubectl is required to validate kustomize rendering",
    )
    def test_kustomize_build_and_disable_restore(self, tmp_path: Path) -> None:
        _run_tutor(tmp_path, "plugins", "enable", "maintenance")
        _run_tutor(tmp_path, "config", "save")

        rendered = subprocess.run(
            ["kubectl", "kustomize", str(tmp_path / "env")],
            capture_output=True,
            text=True,
            check=True,
        )
        docs = [
            doc for doc in yaml.safe_load_all(rendered.stdout) if isinstance(doc, dict)
        ]

        deployments = {
            doc["metadata"]["name"]: doc
            for doc in docs
            if doc.get("kind") == "Deployment"
        }
        services = {
            doc["metadata"]["name"]: doc for doc in docs if doc.get("kind") == "Service"
        }
        configmaps = [doc for doc in docs if doc.get("kind") == "ConfigMap"]

        assert "maintenance" in deployments
        maint_deploy = deployments["maintenance"]
        pod_labels = maint_deploy["spec"]["template"]["metadata"]["labels"]
        caddy_selector = services["caddy"]["spec"]["selector"]
        assert caddy_selector["app.kubernetes.io/name"] == "maintenance"
        for key, value in caddy_selector.items():
            assert pod_labels.get(key) == value

        maint_cms = [
            cm
            for cm in configmaps
            if cm["metadata"]["name"].startswith("maintenance-config-")
        ]
        assert len(maint_cms) == 1
        assert "Caddyfile" in maint_cms[0]["data"]
        assert "index.html" in maint_cms[0]["data"]
        cm_ref = maint_deploy["spec"]["template"]["spec"]["volumes"][0]["configMap"][
            "name"
        ]
        assert cm_ref == maint_cms[0]["metadata"]["name"]

        # Disabling maintenance restores Service/caddy and removes maintenance resources
        _run_tutor(tmp_path, "plugins", "disable", "maintenance")
        _run_tutor(tmp_path, "config", "save")

        restored = subprocess.run(
            ["kubectl", "kustomize", str(tmp_path / "env")],
            capture_output=True,
            text=True,
            check=True,
        )
        restored_docs = [
            doc for doc in yaml.safe_load_all(restored.stdout) if isinstance(doc, dict)
        ]
        restored_deployments = {
            doc["metadata"]["name"]
            for doc in restored_docs
            if doc.get("kind") == "Deployment"
        }
        restored_services = {
            doc["metadata"]["name"]: doc
            for doc in restored_docs
            if doc.get("kind") == "Service"
        }
        restored_maint_cms = [
            doc
            for doc in restored_docs
            if doc.get("kind") == "ConfigMap"
            and doc["metadata"]["name"].startswith("maintenance-config-")
        ]

        assert "maintenance" not in restored_deployments
        assert not restored_maint_cms
        assert (
            restored_services["caddy"]["spec"]["selector"]["app.kubernetes.io/name"]
            == "caddy"
        )
