from __future__ import annotations

import os
from datetime import datetime, timezone
from email.utils import format_datetime
from glob import glob
from typing import Union

import importlib_resources
from tutor import hooks

from .__about__ import __version__


def _parse_iso_utc(raw: Union[str, datetime]) -> datetime:
    """Parse an ISO-8601 timestamp string or datetime and normalize it to UTC."""
    if isinstance(raw, datetime):
        parsed = raw
    else:
        normalized = raw.strip()
        if normalized.endswith(("Z", "z")):
            normalized = f"{normalized[:-1]}+00:00"
        parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def format_retry_after(
    back_online_at: Union[str, datetime, None],
    fallback_seconds: Union[int, str, None] = None,
) -> str:
    """Format the HTTP Retry-After header value per RFC 9110 section 10.2.3.

    When ``back_online_at`` is non-empty, it is parsed as an ISO-8601 timestamp
    or ``datetime`` and returned as an RFC 9110 IMF-fixdate in GMT. Otherwise, a
    positive ``fallback_seconds`` integer is returned as delay-seconds, or
    ``""`` to omit the header.
    """
    if isinstance(back_online_at, datetime) or (
        isinstance(back_online_at, str) and back_online_at.strip()
    ):
        return format_datetime(_parse_iso_utc(back_online_at), usegmt=True)

    if fallback_seconds is not None and str(fallback_seconds).strip():
        seconds = int(fallback_seconds)
        if seconds > 0:
            return str(seconds)

    return ""


def format_iso_utc(back_online_at: Union[str, datetime, None]) -> str:
    """Format an ISO-8601 timestamp as a UTC ISO-8601 string ending in ``Z``."""
    if not isinstance(back_online_at, datetime) and (
        not isinstance(back_online_at, str) or not back_online_at.strip()
    ):
        return ""
    return _parse_iso_utc(back_online_at).strftime("%Y-%m-%dT%H:%M:%SZ")


########################################
# CONFIGURATION
########################################

hooks.Filters.CONFIG_DEFAULTS.add_items(
    [
        ("MAINTENANCE_VERSION", __version__),
        ("MAINTENANCE_DOCKER_IMAGE", "{{ DOCKER_IMAGE_CADDY }}"),
        ("MAINTENANCE_REPLICAS", 1),
        ("MAINTENANCE_TITLE", "Scheduled Maintenance"),
        (
            "MAINTENANCE_MESSAGE",
            "{{ PLATFORM_NAME }} is currently offline for scheduled maintenance. "
            "Please check back shortly.",
        ),
        ("MAINTENANCE_HTML", ""),
        ("MAINTENANCE_BACK_ONLINE_AT", ""),
        ("MAINTENANCE_RETRY_AFTER", 3600),
    ]
)


########################################
# TEMPLATE RENDERING
########################################

hooks.Filters.ENV_TEMPLATE_ROOTS.add_items(
    [
        str(importlib_resources.files("tutormaintenance") / "templates"),
    ]
)

hooks.Filters.ENV_TEMPLATE_TARGETS.add_items(
    [
        ("maintenance/apps", "plugins"),
        ("maintenance/k8s", "plugins"),
    ]
)

hooks.Filters.ENV_TEMPLATE_FILTERS.add_items(
    [
        ("maintenance_retry_after", format_retry_after),
        ("maintenance_iso_utc", format_iso_utc),
    ]
)


########################################
# PATCH LOADING
########################################

for path in sorted(
    glob(str(importlib_resources.files("tutormaintenance") / "patches" / "*"))
):
    with open(path, encoding="utf-8") as patch_file:
        hooks.Filters.ENV_PATCHES.add_item((os.path.basename(path), patch_file.read()))
