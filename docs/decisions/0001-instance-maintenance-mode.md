# 1. Instance Maintenance Mode via Dedicated Tutor Plugin

## Status

- **Status:** Accepted
- **Date:** 2026-12-21

## Context

Previously, OpenCraft's Grove stack provided maintenance mode through an external S3 bucket (`GROVE_MAINTENANCE_S3_BUCKET_ROOT_URL`) and imperative `./tutor <instance> maintenance-mode` CLI commands. That approach does not fit Launchpad's declarative GitOps workflow.

Furthermore, `launchpad-cluster-template` does not ship Tutor plugins directly; external plugins are installed per instance via `PICASSO_EXTRA_COMMANDS` in `config.yml`.

In Open edX instances deployed on Launchpad clusters, all external HTTP/HTTPS entry points route through the instance's `caddy` Kubernetes `Service` on port `80`:

- **Harmony / Traefik Ingress (`k8s_harmony`)** publishes `Ingress` rules for `LMS_HOST`, `CMS_HOST`, `PREVIEW_LMS_HOST`, and `MFE_HOST` targeting `Service/caddy:80` (with `DRYDOCK_INGRESS: false`).
- **Multi-domain setups (`grove-tenants`)** route additional tenant and MFE domains defined in `GROVE_ADDITIONAL_DOMAINS` through `Service/caddy:80`.
- **Optional AWS ALB setups** (such as AWS WAF + ALB configurations) forward all host rules to `Service/caddy:80`.

## Goals

- Allow an instance maintainer to put an instance into maintenance mode by adding `maintenance` to its enabled Tutor plugins and deploying via their existing GitOps flow, and to restore normal service by disabling the plugin and redeploying.
- Intercept **all** domains and Ingress paths for the instance automatically without enumerating hostnames or modifying TLS certificates.
- Serve a simple, customizable static HTML maintenance page from a dedicated lightweight container with proper HTTP `503 Service Unavailable` semantics, including a `Retry-After` header derived from an optional planned back-online timestamp.
- Keep backend pods (`caddy`, `lms`, `cms`, `mfe`) reachable internally (for example via `kubectl port-forward`) so operators can verify upgrades before ending maintenance.
- Avoid modifying Launchpad GitHub Actions workflows or coupling the plugin to `DRYDOCK_INIT_JOBS`.

## Decision

### 1. Dedicated External Repository

Implement the `maintenance` Tutor plugin (package `tutor-contrib-k8s-maintenance`, entry point `maintenance` under `tutor.plugin.v1`) in its own dedicated Git repository outside `launchpad-cluster-template`.

Instance maintainers remain responsible for installing the package (via `PICASSO_EXTRA_COMMANDS`), adding `maintenance` to the enabled plugins list, regenerating `env/`, and syncing via ArgoCD. No Launchpad GitHub Actions workflows need to be modified to manage or automate maintenance toggling.

### 2. Traffic Routing Architecture

When enabled, the plugin deploys a lightweight `Deployment/maintenance` pod and redirects `Service/caddy` to it via Tutor's `k8s-override` Kustomize patch:

```mermaid
flowchart LR
    Client["External Traffic\n(LMS, Studio, Preview, MFEs,\nAdditional Tenant Domains)"]
    Ingress["Cluster Ingress\n(Harmony Traefik / AWS ALB)"]
    SvcCaddy["Service/caddy :80\n(in instance namespace)"]
    PodCaddy["Deployment/caddy\n(normal mode)"]
    PodMaint["Deployment/maintenance\n(Caddy serving index.html + HTTP 503)"]
    Backends["LMS / CMS / MFE Pods"]

    Client --> Ingress --> SvcCaddy
    SvcCaddy -. "Normal mode\n(selector: caddy)" .-> PodCaddy --> Backends
    SvcCaddy == "maintenance plugin enabled\n(selector: maintenance)" ==> PodMaint
```

Key design choices:

- **Reuse Caddy container image:** `Deployment/maintenance` defaults to `{{ DOCKER_IMAGE_CADDY }}` (overridable via `MAINTENANCE_DOCKER_IMAGE`), which is already cached on cluster nodes by Tutor's `caddy` deployment and requires no custom image builds.
- **Content-hashed ConfigMap:** A `ConfigMap` (`maintenance-config`) is generated via `kustomization-configmapgenerator` containing a minimal `Caddyfile` and `index.html` (rendered from `PLATFORM_NAME`, `MAINTENANCE_TITLE`, `MAINTENANCE_MESSAGE`, optional `MAINTENANCE_BACK_ONLINE_AT`, or a full `MAINTENANCE_HTML` override). Editing the message or HTML changes the ConfigMap hash suffix and automatically triggers a rolling update.
- **Kustomize resource registration:** `plugins/maintenance/k8s/deployment.yml` is added through Tutor's `kustomization-resources` patch.
- **Selector override:** `k8s-override` patches `Service/caddy` to set `spec.selector.app.kubernetes.io/name: maintenance`. Tutor's Kustomize `labels` configuration (with `includeSelectors: true`) propagates matching `app.kubernetes.io/instance` and `app.kubernetes.io/managed-by` labels to both `Deployment/maintenance` and `Service/caddy` automatically.

### 3. HTTP Semantics and Planned Back-Online

- **Status and caching:** Port `:80` responds to all hosts and paths with HTTP `503 Service Unavailable` and `Cache-Control: no-store, no-cache, must-revalidate` so browsers, CDNs, and search crawlers do not cache the maintenance page.
- **HTTP methods:** `GET` and `HEAD` requests receive the rendered `index.html` with status `503`; non-read methods (`POST`, `PUT`, `DELETE`, etc.) receive a concise plain-text `503` response rather than `405 Method Not Allowed`.
- **Pod health probes:** An internal-only port (`:8081/healthz`) returns `200 OK` for Kubernetes readiness and liveness probes so port `:80` can return `503` unconditionally for every path.
- **Planned back-online:** Per [RFC 9110 Section 10.2.3](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3), the `Retry-After` response header accepts either an HTTP-date (IMF-fixdate in GMT) or a non-negative integer number of delay-seconds:
  - The plugin accepts an optional ISO-8601 timestamp setting - `MAINTENANCE_BACK_ONLINE_AT`, e.g. `"2026-12-12T14:00:00Z"` (with or without timezone). When the env is generated by `tutor config save`, the plugin converts it to an RFC 9110 HTTP-date in UTC (for example, `Retry-After: Sat, 12 Dec 2026 14:00:00 GMT`) for the `Caddyfile` header, and displays the planned return time on `index.html`.
  - Using an absolute HTTP-date lets clients naturally count down to the fixed target time without regenerating Kubernetes manifests, unlike static delay-seconds.
  - When `MAINTENANCE_BACK_ONLINE_AT` is not set, the plugin falls back to `MAINTENANCE_RETRY_AFTER` (integer delay-seconds, default `3600`), or omits `Retry-After` if neither is configured (`0` or empty).

### 4. Explicit Non-Goals and Boundaries

- **No Launchpad workflow changes:** GitHub Actions workflows in `launchpad-cluster-template` remain unchanged.

## Alternatives Considered

- **Patching `Ingress` manifests directly via Kustomize:** Rejected because Kustomize JSON 6902 patches do not support array wildcards across variable-length `spec.rules[]` lists, cannot cover Terraform-managed AWS ALB Ingresses, risk TLS/Ingress reconciliation churn, and couple tightly to `k8s_harmony`'s Ingress naming.
- **Bundling the plugin inside `launchpad-cluster-template`:** Rejected because `launchpad-cluster-template` ships no Tutor plugins; a dedicated repository enables independent versioning, CI, and clean separation between cluster orchestration and Tutor plugin code.
- **Legacy S3-backed maintenance page (Grove):** Rejected because it depends on external bucket setup and imperative `./tutor` CLI commands rather than GitOps manifests.

## Consequences

### Positive

- Covers all instance domains and Ingresses (Harmony/Traefik, `grove-tenants`, AWS ALB) uniformly with zero TLS certificate or Ingress churn.
- Requires no custom Docker image build or registry push.
- Leaves backend workloads (`caddy`, `lms`, `cms`, `mfe`) accessible internally via `kubectl port-forward` during maintenance for pre-launch verification.
- Clean teardown via GitOps: disabling the plugin restores `Service/caddy`'s selector to `caddy` and ArgoCD prunes `Deployment/maintenance` and `ConfigMap/maintenance-config-*`.
- Standards-compliant `503` responses with optional absolute `Retry-After` HTTP-date based on planned recovery time.

### Negative and Operational Caveats

- **Tutor `PLUGINS` persistence with Picasso:** Because Launchpad's `generate-env-dir` workflow runs `tutor picasso run-extra-commands` followed by `tutor config save` and commits `config.yml` back to git, `tutor plugins enable maintenance` persists `maintenance` under the `PLUGINS:` key in `config.yml`. Removing `maintenance` solely from `PICASSO_EXTRA_COMMANDS` will **not** disable it; operators must remove `maintenance` from `PLUGINS:` (or run `tutor plugins disable maintenance`) as well.
- **Dependency on `Service/caddy`:** Assumes external Ingresses route through `Service/caddy:80` (Launchpad's default with `DRYDOCK_INGRESS: false`). Non-standard setups with `DRYDOCK_INGRESS: true` that bypass `Service/caddy` directly to `lms`/`cms` will not be intercepted.
- **Stale `Retry-After` timestamp:** If maintenance extends past `MAINTENANCE_BACK_ONLINE_AT`, clients receive a past HTTP-date and may retry immediately until the operator updates the timestamp or disables maintenance mode.

## References

- [OEP-19: Developer Documentation](https://docs.openedx.org/projects/openedx-proposals/en/latest/best-practices/oep-0019-bp-developer-documentation.html)
- [RFC 9110 Section 10.2.3: Retry-After](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3)
- [Launchpad Cluster Template](https://github.com/open-craft/launchpad-cluster-template)
- [Open edX Harmony](https://github.com/openedx/openedx-k8s-harmony)
