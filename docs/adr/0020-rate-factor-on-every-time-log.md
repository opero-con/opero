# ADR-0020: Every time log has its project's rate factor; Track costs only decides the warning

- **Status:** Accepted
- **Date:** 2026-12-06
- **Affects:** Project, Activity Type (Project Rate Factor), Timesheet
- **Supersedes:** in [ADR-0019](0019-project-rate-factors.md), rows of projects that do not track costs having no rate factor

## Context

ADR-0019 left time logs of projects that do not track costs without a rate factor. ERPNext's Timesheet refuses to submit a time log without an Activity Type when the timesheet has an employee ("Row 1: Activity Type is mandatory"), so those timesheets could not be submitted at all.

## Decision

- Every time log takes its project's rate factor. A project without one gets it on first use, named as in ADR-0019.
- Track costs no longer decides whether a row has a rate factor. It decides whether submitting warns about hours with no personnel rate, and whether saving the project creates the rate factor up front so the PM can add rates.

## Consequences

- A project that does not track costs is still costed from any personnel rates added to its rate factor; without them its hours cost 0 and nothing warns.
