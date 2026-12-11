# ADR-0024: A stakeholder has one type, for what it is, and roles, for what it is to Opero

- **Status:** Accepted
- **Date:** 2026-12-11
- **Affects:** Stakeholder, Stakeholder Type, Stakeholder Website Listing, website enterprise and partner publishing, Deploy Center, loading from the website, desk Enterprises and Partners links
- **Supersedes:** in [ADR-0022](0022-stakeholders.md), one or more Stakeholder Types per stakeholder; in [ADR-0023](0023-stakeholder-website-sections.md), website sections keyed on Stakeholder Types

## Context

ADR-0022 gave each stakeholder one or more Stakeholder Types, and ADR-0023 made Partner one of them. The list now holds two kinds of value. Utility, Regulator and Association say what an organization is. Enterprise and Partner say what it is to Opero: a business Opero supports, or an organization it works alongside. A utility can be a partner, and a company can be a supported enterprise. With one list, a utility that is also a partner carries the types Partner and Utility side by side, and filtering by type mixes the two questions.

The website follows the relationship, not the kind of organization: the enterprises page lists supported enterprises and the partner strip lists partners, whatever they are.

## Decision

- **Type** is what the stakeholder is. A stakeholder has at most one, a Link to the site-managed Stakeholder Type master (for example Utility, Regulator, Association, NGO, Company, Government Agency). Type names stay site data.
- **Roles** are what the stakeholder is to Opero. A stakeholder has zero or more, through the Table MultiSelect **Stakeholder Role Detail** linking the new site-managed **Stakeholder Role** master (for example Enterprise, Partner, Funder).
- **Website sections are keyed on roles.** ADR-0023's section table, listing rules and live-listing guard carry over with "role" in place of "type": the Enterprise role gives the Enterprises section, the Partner role the Partners section, and a role with a live listing stays until that listing is unpublished and deployed. Enterprise and Partner are created by migration and on install, since the code relies on them.
- The enterprise lifecycle Status shows for stakeholders with the Enterprise role.
- Type is a plain field, so it is a standard list filter, and the Stakeholder list leads with it. Roles get the list's custom child-table filter, and the desk Enterprises and Partners links filter by role.
- The field label is **Roles**, on the Stakeholder form only. Frappe's own Role (user permissions) is a different DocType; the master is named Stakeholder Role to keep them apart.

### Migration

- Stakeholder Type rows whose type has a Stakeholder Role of the same name become Stakeholder Role rows, and those types are deleted. Enterprise and Partner always are roles; a site adds others, such as Funder, as Stakeholder Roles.
- A stakeholder left with one other type gets it as its Type. A stakeholder with no other type is left without a Type, to be set by hand.
- A stakeholder with two or more other types stops the migration with their IDs, so they are resolved by hand rather than by a silent pick: add a Stakeholder Role for each type that is a relationship, or keep one type, then migrate again.
- Website listings, their statuses and the public website are unchanged.

## Consequences

- Filtering by type and by role answers separate questions, and a record carries no mixed values.
- Stakeholders that had only Enterprise or Partner have no Type after the migration until someone sets one. The list's Type filter shows them as empty.
- Code that reads `stakeholder_types` (sections, listing sync, the slug check, loading from the website, the Enterprise-only Status) moves to roles. Loading a website file adds the section's role, not a type.
- Mailing list filters or reports that used types must say whether they mean type or role.

## Open questions

- Should Type be required for organizations once existing records have one? This ADR leaves it optional so the migration needs no guess.
