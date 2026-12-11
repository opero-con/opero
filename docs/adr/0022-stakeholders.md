# ADR-0022: Stakeholder records every organization and individual Opero works with

- **Status:** Accepted
- **Date:** 2026-12-08
- **Affects:** Enterprise (renamed), Contact, Address, website enterprise publishing
- **Supersedes:** none

## Context

Opero keeps enterprises as Enterprise records, with their people as linked Contacts. Mailing lists also cover utilities, funders, development partners and agencies. These have no record of their own: their name lives only as free text in a Contact's company, so a list cannot be filtered by kind of organization and the same organization is typed differently on each Contact.

One organization often plays several roles, for example an enterprise that also funds others and sits on a sector working group. Individuals, such as independent researchers, play the same roles in a personal capacity.

ERPNext's Customer and Supplier do not fit: the relationship is not buying or selling. A doctype per role would copy the same fields several times and duplicate any organization with more than one role. The name must suit both organizations and individuals; Party and Account are ERPNext accounting terms and Entity already means a Company in Opero (see `docs/entity_scoping.md`).

## Decision

- **Stakeholder** replaces Enterprise. The DocType is renamed, so existing records, their IDs, and their linked Contacts and Addresses carry over. `enterprise_*` fields become `stakeholder_*`.
- **Stakeholder Kind** is Organization or Individual, as ERPNext's Customer Type is Company or Individual.
- **Stakeholder Type** is a site-managed master (for example Enterprise, Utility, Funder, Agency, Researcher). A stakeholder has one or more types through the Table MultiSelect **Stakeholder Type Detail**. Type names are site data, not code.
- Existing records get the type Enterprise.
- The enterprise lifecycle status, website publishing fields, logo and sort order apply only when the types include Enterprise. Only those stakeholders publish to the website, still at `content/enterprises/<slug>.md`, so the public site is unchanged.
- WASH Category stays and applies to every stakeholder.
- Contacts remain people. A Contact links to the stakeholder it works for; an Individual stakeholder links to the Contact for that same person. Mailing lists keep working through Contacts as documented in `docs/mailing-lists.md`.
- New stakeholders get `S` plus five random digits; existing `E` IDs are kept.

## Consequences

- One list answers "who are our funders" or "which utilities do we know", including organizations with several roles.
- The rename touches website publishing, loading from the website, the Website Enterprises page, the form script, workspace links and tests; a patch migrates the DocType and sets the Enterprise type.
- Organization names that exist only as a Contact's free-text company are not converted automatically; they are created as stakeholders through data import.
- Statuses for non-enterprise types are deferred until there is a need for them.
- WASH Personnel stays a separate consultant roster; a person can be both a Contact of a stakeholder and WASH Personnel. (Later dropped: the roster was never used, so WASH Personnel and the lists only it used were removed. A consultant can be an Individual stakeholder.)
