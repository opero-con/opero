# ADR-0023: Partner is a stakeholder type, and each website section is published on its own

- **Status:** Accepted
- **Date:** 2026-12-11
- **Affects:** Stakeholder, Partner (removed), website enterprise and partner publishing, Deploy Center, loading from the website
- **Supersedes:** [ADR-0003](0003-standalone-website-partners.md), Partner as a standalone DocType; in [ADR-0022](0022-stakeholders.md), publishing only for the Enterprise type and one Publish checkbox and website status per stakeholder

## Context

ADR-0022 made Stakeholder the record for every organization and individual Opero works with, but left Partner as a separate DocType. A Partner holds only a name, URL, logo, Publish checkbox and order, and exists to fill the website's partner logo strip from `content/partners/`. An organization that is both a funder and a website partner therefore has two records: a Stakeholder for its contacts and mailing lists, and a Partner for its logo. Some organizations are already both an enterprise and a partner.

Partner is a role, which is what stakeholder types describe. Making it a type means one stakeholder can appear in two website sections, for example the enterprises page and the partner strip. A single Publish checkbox and website status per stakeholder, as ADR-0022 has them, cannot say "on the partner strip, but not on the enterprises page".

## Decision

- **Partner** is a Stakeholder Type, alongside Enterprise. The Partner DocType is removed.
- A **website section** is a part of the website that lists stakeholders of one type, written to its own content folder:

  | Type | Section | Content |
  |------|---------|---------|
  | Enterprise | Enterprises | `content/enterprises/<slug>.md` |
  | Partner | Partners | `content/partners/<slug>.md` |

  Which types have a section, and where their files go, is code, because it is the website's structure. Other types, such as Utility or Funder, have no section and never publish. Enterprise and Partner are created by migration and on install, since the code relies on them; other type names stay site data.
- Publishing is per section. A stakeholder has one **Website Listing** row for each section its types give it, holding that section's Publish checkbox, website status (the five statuses of ADR-0004), and order. Each row follows the publish lifecycle on its own, and each row is its own file in the Deploy Center.
- A stakeholder has one name, logo and website URL, shared by its sections. The partner frontmatter keeps its `url`, taken from the stakeholder's Website.
- A type with a live listing (Published, To update, To unpublish) cannot be removed until that listing has been unpublished and deployed, so no page is left orphaned on the website. A listing that was never live is dropped with its type.
- Website slugs come from the stakeholder's name and must be unique within a section, not across sections.

### Migration

- Each Partner becomes a Stakeholder of kind Organization and type Partner. It keeps its `P` ID, URL (as Website) and logo, and gets a Partners listing with its Publish checkbox, status and order.
- A Partner whose name matches an existing stakeholder by website slug merges into it instead: the stakeholder keeps its ID, gains the Partner type and listing, and takes the partner's logo and URL only where it has none.
- Each enterprise's Publish checkbox, website status and order move into its Enterprises listing, and those fields leave the Stakeholder.
- The public website is unchanged: the same files at the same paths with the same frontmatter.

## Consequences

- One record per organization, whatever its roles; the partner strip and the enterprises page can show different organizations, and the same organization differently.
- The publish status helpers, the Deploy Center, per-record deploy (ADR-0007) and loading from the website work on listings instead of whole records. Loading a partner file upserts a stakeholder by slug or name and adds the Partner type, as loading an enterprise does.
- Rows in the Deploy Center name the stakeholder and the section, so an organization in both sections appears twice, once per file.
- Merging is by slug only. Organizations whose partner and enterprise names differ stay separate and must be merged by hand.
- Website links in the desk open the Stakeholder list filtered to the section's type.
