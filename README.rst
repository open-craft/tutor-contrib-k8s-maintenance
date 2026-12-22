maintenance plugin for `Tutor <https://docs.tutor.edly.io>`__
#############################################################

Kubernetes maintenance mode plugin for Tutor. When enabled, it deploys a
lightweight Caddy container serving a static HTML maintenance page (HTTP ``503``)
and redirects ``Service/caddy`` to it via Kustomize so all Ingress routes for the
instance serve the maintenance page without modifying TLS certificates or
backend workloads.

Installation
************

.. code-block:: bash

    pip install git+https://github.com/open-craft/tutor-contrib-k8s-maintenance

Usage
*****

Enable maintenance mode and regenerate the Tutor environment:

.. code-block:: bash

    tutor plugins enable maintenance
    tutor config save

While maintenance mode is active, Tutor's ``caddy`` and backend deployments keep
running. You can bypass the maintenance page to verify the instance directly
before bringing it back online:

.. code-block:: bash

    kubectl -n <namespace> port-forward deploy/caddy 8080:80

Disable maintenance mode and regenerate the Tutor environment:

.. code-block:: bash

    tutor plugins disable maintenance
    tutor config save

Configuration
*************

.. list-table::
   :header-rows: 1

   * - Setting
     - Default
     - Description
   * - ``MAINTENANCE_TITLE``
     - ``Scheduled Maintenance``
     - Heading and HTML ``<title>`` prefix for the default maintenance page.
   * - ``MAINTENANCE_MESSAGE``
     - ``{{ PLATFORM_NAME }} is currently offline for scheduled maintenance. Please check back shortly.``
     - Body text shown on the default maintenance page.
   * - ``MAINTENANCE_BACK_ONLINE_AT``
     - ``""``
     - Optional ISO-8601 timestamp (e.g. ``2026-12-12T14:00:00Z``). When set, emits an RFC 9110 ``Retry-After`` HTTP-date header in GMT and displays the expected return time on the page.
   * - ``MAINTENANCE_RETRY_AFTER``
     - ``3600``
     - Fallback ``Retry-After`` delay in seconds when ``MAINTENANCE_BACK_ONLINE_AT`` is empty. Set to ``0`` or ``""`` to omit the header.
   * - ``MAINTENANCE_HTML``
     - ``""``
     - Optional raw HTML document overriding the built-in maintenance page template verbatim.
   * - ``MAINTENANCE_REPLICAS``
     - ``1``
     - Replica count for ``Deployment/maintenance``.
   * - ``MAINTENANCE_DOCKER_IMAGE``
     - ``{{ DOCKER_IMAGE_CADDY }}``
     - Container image used for ``Deployment/maintenance``.

Architecture Decisions
**********************

See `docs/decisions/0001-instance-maintenance-mode.md <docs/decisions/0001-instance-maintenance-mode.md>`__ for the full design rationale.

Development
***********

Install development dependencies and run lint, type, format, and unit tests:

.. code-block:: bash

    pip install -e ".[dev]"
    make test

This repository follows `Conventional Commits <https://www.conventionalcommits.org/>`__. To validate commit messages locally before committing, install the ``commit-msg`` hook with `pre-commit <https://pre-commit.com/>`__:

.. code-block:: bash

    pre-commit install --hook-type commit-msg

License
*******

This software is licensed under the terms of the AGPLv3.
