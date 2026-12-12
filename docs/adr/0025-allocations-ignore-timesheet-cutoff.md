# ADR-0025: Monthly allocations stay open after the timesheet cutoff

- **Status:** Accepted
- **Date:** 2026-12-12
- **Affects:** Monthly Time Allocation, Task Time Budget
- **Supersedes:** in [ADR-0021](0021-hours-planning-on-the-task-grid.md), the month lock after the timesheet submission cutoff, and Free ignoring that lock

## Context

ADR-0021 locked a month's allocations once the timesheet submission cutoff for it (the 3rd of the next month) had passed, leaving only the Time Allocation Manager able to change them. The cutoff is the deadline for submitting timesheets. Planning is the project manager's job. A timesheet submitted on time but over its month's allocation still waits for approval after the cutoff, and the project manager could not raise the month to cover it.

## Decision

- The timesheet submission cutoff applies to timesheets only. Monthly Time Allocations and Task Time Budgets can be changed in any month, past ones included, subject to the budget checks and the timesheet floor in ADR-0021.
- The Time Allocation Manager role remains the one role that can submit a timesheet after its cutoff.

## Consequences

- Free unused hours no longer needs to bypass a lock. It still lowers only past months, and never below the hours submitted on timesheets.
