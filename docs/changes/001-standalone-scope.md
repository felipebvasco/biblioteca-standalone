# 001 — Scope of the self-hosted edition

## Asked

On 2026-12-21 the owner of the project asked for a project similar to Hub dos Livros
(`felipebvasco/biblioteca-reassembled`), but **not in a SaaS style**: each library downloads the files, hosts them
on its own server, configures every part of it, and administers all of the available features itself. Every feature
of the multi-tenant edition is to be used as the base. For every new feature: unit tests, mass tests, a check that
it scales to many users, and then a neutral agent that reads only the documentation and checks that what is built
fits the scope.

Decisions taken with the owner of the project the same day:

| Question | Decision |
|---|---|
| Starting point | Copy the multi-tenant code and adapt it in pull requests |
| Stack | Same: Django + DRF, React + TypeScript + Mantine, PostgreSQL, Docker Compose, plus a production compose |
| Configuration | First-run web setup wizard + in-app Administração panel; `.env` only for infrastructure |
| Purpose | Study project, with a realistic self-hosted deployment (HTTPS, backup) documented and tested |
| Name | Repository `biblioteca-standalone`; product stays **Hub dos Livros** |
| Roles | Owner (one or more), manager, worker, member; no platform admin |
| Branches (filiais) | No: one unit per installation |
| Scale to prove | "Large library": 50,000 members, 200,000 copies, 1,000,000 loans, 200 concurrent users, p95 < 500 ms |
| Member sign-up | Owner chooses: open on the site (sign-up = membership) or desk only |
| Public catalog | Configurable, on by default |
| Legal documents | One set (Terms + Privacy), the library's own, published by the owners |

## Done

- Repository created (public, `main` protected with the same required CI checks as the multi-tenant edition).
  The first commit on `main` is an exact copy of the multi-tenant code at `d0ec54b`, so every adaptation shows up
  as a reviewable diff.
- `docs/requirements.md` rewritten for one library per installation:
  - §1 overview; §2.1 the library is the controller, no third parties by default; §2.1.1 one set of legal documents.
  - §3.1 roles without platform admin; §3.2 membership = active member account, sign-up modes, owner recovery
    command; §3.2.1 library data in the wizard; §3.2.4 setup wizard (with a one-time setup code so a stranger cannot
    claim a fresh server); §3.2.5 Administração.
  - §4–§7 adapted: no joining/leaving, one card per member, public catalog, minors' membership request, audit
    visibility (owners see account and security events, managers see library events), LGPD panel without a separate
    library policy, branding everywhere including login and public pages.
  - §8.1 scalability targets and the load test method; §8.2 self-hosted deployment.
  - §9 per-PR documentation, load test and neutral review; §10 the roadmap of six pull requests and what is out of
    scope.
- `README.md` rewritten; `docs/changes/` created with this file and an index.

Decisions I took while writing the scope (the owner of the project can change them):

- Ending a membership is the account deletion in Meu perfil (no separate "leave").
- A minor's membership waits for staff approval; until then they browse but cannot borrow. A minor registered at the
  desk is approved in the same step; at 18 a pending request is approved automatically.
- Audit log: owners see everything, managers do not see account/security events or Administração changes.
- The SMTP password is stored encrypted and never shown again.

## How to test

Read `docs/requirements.md` and check that it describes a single-library, self-hosted product with every feature of
the multi-tenant edition. No code changed in this pull request.

## Unit tests

No code changed. CI runs the inherited test suite unchanged.

## Mass and load tests

Not applicable (no code). The method and targets are defined in requirements §8.1 and start in roadmap step 3.

## Neutral review

A fresh agent read only the four documentation files (no code) with the owner's original request.
**Verdict: APPROVED WITH CHANGES.** It found the scope fits the request and every decision. Changes made because of
it:

1. **SMTP not set up** is now defined (§3.2.4 step 4): emails wait in the outbox, owners see a banner, open sign-up
   cannot be turned on until SMTP works.
2. **Integrations** are on by default and each can be turned off; §2.1 and §3.2.5 now agree.
3. **Backups** are turned on and sized in Administração › Sistema, not in `.env` (§3.2.5, §8.2).
4. **Time zone** is fixed to `America/Sao_Paulo` (removed from the wizard; other zones out of scope).
5. Leftover multi-tenant wording removed (§3.3, §5, §7.2, §7.4) and the §7 table split: managers handle data
   requests, owners publish documents and edit the DPO.
6. Load tests start at step 3 (which load-tests everything carried over); reference hardware stated in §8.1.
7. Scheduler list completed; data requests from people with an account (anonymized people write to the DPO);
   desk-registered and imported members accept the documents at first login; the Django admin exists only in the
   development compose.
8. §8.2 gained releases and changelog, rollback, a tested restore, off-site copies, secret key rotation, email
   deliverability (SPF/DKIM/DMARC), minimum server, outbox failure banner. CSV import of the collection and members
   added to the roadmap as step 7.
