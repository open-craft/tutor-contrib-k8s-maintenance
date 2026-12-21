# Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) for **tutor-contrib-k8s-maintenance**, following the Open edX community's [OEP-19 (Developer Documentation)](https://docs.openedx.org/projects/openedx-proposals/en/latest/best-practices/oep-0019-bp-developer-documentation.html) guidelines and Michael Nygard's lightweight ADR format.

## Format and Conventions

- **File naming:** Zero-padded four-digit sequence number followed by a short kebab-case title: `NNNN-short-kebab-title.md` (for example, `0001-instance-maintenance-mode.md`).
- **Standard sections:**
  - **Status:** Lifecycle state (`Proposed`, `Accepted`, `Rejected`, `Deprecated`, or `Superseded by ...`) and date.
  - **Context:** Background, problem statement, and technical/operational constraints.
  - **Decision:** The chosen design and its rationale.
  - **Consequences:** Positive outcomes, negative trade-offs, operational caveats, and follow-up implications.
- **Immutability:** Once an ADR is `Accepted`, it serves as a historical record. If a decision changes later, write a new ADR that supersedes it rather than rewriting the accepted record.

## Decisions Index

| ADR | Title | Status | Date |
| --- | --- | --- | --- |
| 0001 | [Instance Maintenance Mode via Dedicated Tutor Plugin](0001-instance-maintenance-mode.md) | Accepted | 2026-12-21 |
