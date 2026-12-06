# ADR-0019: The project owns its rate factor, and costing is a project setting

- **Status:** Accepted; rows without a rate factor superseded by [ADR-0020](0020-rate-factor-on-every-time-log.md)
- **Date:** 2026-12-06
- **Affects:** Project, Activity Type (Project Rate Factor), Activity Cost, Timesheet

## Context

Timesheet costs come from ERPNext's Activity Cost: a person's costing and billing rates for an Activity Type. Opero relabels the Activity Type "Project Rate Factor" and names it `{project} Rate Factor`, so each project has exactly one. Every Activity Cost hangs off it, and a time log without one is costed at 0.

People still created the rate factor by hand and picked it on each timesheet row, though the project already decides it. Submitting refused rows without one, so a project nobody had set up blocked its timesheets (4 open projects in December 2026, including all of Nicola Greene Consulting's, which does not cost time). A person without an Activity Cost on the project was costed at 0 with no warning.

## Decision

- A Project has a **Track costs** checkbox, on by default. Saving a project that tracks costs creates its rate factor if it has none.
- On every timesheet save, each row's rate factor is set from the row's project: the project's rate factor when it tracks costs, none when it does not. People no longer pick it, and the form no longer shows a picker.
- Submitting a timesheet warns, without refusing, when a row on a project that tracks costs has no costing or billing rate. Only the PM can add the missing Activity Cost, so refusing would block the person logging time.
- Personnel rates stay Activity Costs on the rate factor, entered as before.

## Consequences

- Existing projects track costs when they already have a rate factor; the others (mostly completed or cancelled) do not. A PM ticks Track costs to start costing one, which creates its rate factor.
- Changing a row's project or the project's setting clears the row's rates, so ERPNext looks them up again for the new rate factor.
- ERPNext converts Activity Cost rates from the site default currency (KES). A project of a company in another currency that tracks costs needs exchange rates from KES.
