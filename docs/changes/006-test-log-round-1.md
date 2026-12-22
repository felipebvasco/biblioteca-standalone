# 006 — Fixes from the first end-to-end browser test

Outside the roadmap: the first run of the browser test guide, done by a browser agent on 2026-12-22.

## Asked

The owner sent the test log and asked for three things:

1. Judge whether each problem found is really valid.
2. Get a second opinion from an independent agent.
3. After comparing the two, fix what is needed.

The log had 61 tests passed, 2 failed, 3 partial and 1 not tested, with 11 divergences (D1–D11) and some
observations.

The tester did not reset the demo before running, so some numbers were off for reasons outside the code: the
library still had the display name "+Leitura Brasil" and a logo, the demo had been seeded the day before (Bruno
7 days late instead of 6, a fine of R$ 11,67) and there was an extra owner. These were not counted as bugs.

## Triage: two independent opinions

| Item | Our verdict | Independent agent | Done |
|---|---|---|---|
| D1 Home counts a late loan as "vence em breve" | Bug | Bug | Fixed |
| D2 No "Acessar como" for Juliana | By design; the demo lacked the case | Same | Juliana is now also a member in the demo |
| D3 Account emails without the library | Bug (§3.2.2: every email) | Bug | Fixed |
| D4 Registered name mixed with the display name | Bug (§7.4) | Bug | Fixed |
| D5 "Você já pode pegar livros" while overdue | Bug (copy) | Bug (copy) | Fixed |
| D6 "Membro desde" one day apart | Bug (UTC date on the card) | Bug | Fixed |
| D7 Demo without a DPO | Demo gap | Demo gap | DPO added to the demo |
| D8 Audit shows "good → repair" | Bug | Bug | Fixed |
| D9 Badges cut in tables | Bug (UX) | Bug (UX) | Fixed |
| D10 Branding screen says the login keeps the Hub look | Bug (old copy) | Bug | Fixed |
| D11 Gender agreement in two texts | Bug (copy) | Bug (copy) | Fixed |
| Obs: a blocked member sees active buttons on a book page | UX flaw | Optional | Block notice on the book and magazine pages |
| Obs: "Bloqueados" counter stale | Not a bug | Not a bug: the list reloads when the panel closes | Nothing |
| Obs: deactivating staff has no confirmation; they still log in | By design | By design | §7 now states it: the role ends at once (open sessions too), no confirmation since Reativar undoes it, the account and any membership stay; test added |
| Obs: demo loan due on 25/12 (holiday) | Demo bug | Demo bug | Fixed |

On D2: the "Você não é membro de +Leitura Brasil" message the tester saw in the Acervo was correct. It is what a
staff account with no membership sees (§2.1: staff role and membership are separate), with the way to become a
member. The demo simply had no staff member who was also a member.

The two opinions agreed on every divergence. They differed only on the blocked member's buttons: we fixed it,
since it is cheap and avoids a refusal after the click.

## Done

### Backend

- **D3:** `mail.send` uses the installation's library when none is given. Sign-up, password, email change,
  invitation and deletion emails now carry the library's header and footer, like every other email.
  - Only an email sent before the setup (no library yet) keeps the Hub look alone.
  - The `.invalid` test addresses are skipped before anything else, so they cost no query.
  - The footer carries only the library's registered contact (§3.2.1), which is public. The text of each email is
    unchanged: the notice sent to the *old* address on an email change says no more than before.
  - The footer line from the multi-library edition, "Hub dos Livros: suas bibliotecas em um só lugar", is now
    "Enviado pelo Hub dos Livros, o sistema da biblioteca".
- **D4:** the display name replaces the registered name in:
  - the staff invitation and "new role" emails (subject and text);
  - the catalog and magazine lists;
  - the library shown on loans, line places and fines.

  Legal records keep the registered name (the LGPD data download, legal documents), as §7.4 says.
- **D6:** the card and its PDF show the member-since date in São Paulo time (§2.2), like the members list. They used to show the UTC
  date: anyone who joined after 21:00 got the next day.
- **D8:** the audit log shows a field with fixed options by its label ("Bom → Em reparo", roles, ratings),
  wherever it appears in the list of changes.
- **Staff deactivation** (no code change): a test now pins that an open session loses staff access on its next
  request, and that the person keeps their account and membership.
- **Demo (`seed_demo`):**
  - Juliana (worker) is also a member, so the "Acessar como" switch can be tried (§2.1: staff can be members);
  - the library gets a data protection officer (kept if one exists);
  - loans moved back in time fall due on a day the library opens, as at the counter.

### Frontend

- **D1:** the home summary says "N atrasado(s)" for loans past their due date, and "vence(m) em breve" only for
  those due today to 2 days.
- **D4:** page subtitles (Balcão, Empréstimos, Filas, Membros, Multas, Painel, Equipe, Auditoria) and the title of
  Minha biblioteca use the display name. The form in Dados da biblioteca still edits the registered name.
- **D9:** badges are never narrower than their text, so a narrow column no longer cuts them.
- **Copy** (pt-BR and English):
  - **D5:** "…Enquanto isso, esta multa não impede novos empréstimos.";
  - **D10:** the color applies to the whole app, login, sign-up and emails included; the background, status
    colors and setup wizard keep the Hub look. The display-name hint adds the header and the browser tab;
  - **D11:** "Ler o texto completo: Termos de Uso"; "Ana saiu da fila."
- **Blocked member:** the block notice (reason and end date) also shows on a book's and a magazine's page, above
  the borrow buttons.

### Docs

- [requirements](../requirements.md) §3.2.2: every email, the account emails included, carries the library, and
  the footer line.
- §3.2.2: the full list of account emails; the footer shows only the library's public, registered contact.
- §7: deactivating staff removes the role at once, with no confirmation step, and keeps the account and any
  membership.
- §7.4: everywhere the display name is used, and what keeps the registered name.
- §4: the card's member-since date is the São Paulo day.
- [004](004-demo-data.md) has an "Updated by 006" note; [005](005-library-tab-and-header.md) points to the new
  footer line; the README `seed_demo` line points to 004 and 006.
- The manual test guide kept outside the repository (the PDF and the browser guide) was updated: Juliana as a
  member, the DPO, the new footer line, Bruno's "atrasado", the badges and the audit labels.

## How to test

Reset the demo first (`down -v`, `up -d`, `seed_demo --covers`). Then, from the browser test guide:

- **D1:** on Bruno's home: "1 emprestado · 1 atrasado". A loan due within 2 days (Gabriela's) says "vence em
  breve"; an overdue one never does.
- **D5:** after Bruno pays online, the notice no longer promises he can borrow.
- **D2:** as Juliana, the "Acessar como" switch shows. Switch to "Minha área de membro" and back. The session still
  ends after 30 minutes without use (the staff timeout, §3.2.2).
- **Staff deactivation:**
  - deactivate the invited worker (T9.3) while they are logged in elsewhere: their next staff action is refused,
    and after a reload the staff menu is gone;
  - deactivating Juliana leaves her member area.
- **D7:** Minha biblioteca shows the data protection officer.
- **D3:** in Mailpit, the account emails (T2.3, T2.5, T4.10, T9.2) have the library's name in the header and its
  data plus "Enviado pelo Hub dos Livros, o sistema da biblioteca" in the footer. The pre-setup case (no library
  yet) is covered by the unit tests.
- **D4**, with a display name set, it is used by:
  - page subtitles, Minha biblioteca and the catalog;
  - the library on loans, line places and fines;
  - the subject of the invitation and "new role" emails.
- **D6:** the card's "Membro desde" matches the members list.
- **D8:** change a copy to "Em reparo"; the audit event reads "Bom → Em reparo".
- **D9:** at about 1450 px wide, the status and role badges are whole.
- **D10:** Identidade visual says the color covers login, sign-up and emails, and the display-name hint names the
  header and the browser tab (also in English).
- **D11:** the consent link reads "Ler o texto completo: Termos de Uso" ("Read the full text: Terms of Use");
  removing someone from a line says "Ana… saiu da fila." ("… left the line.").
- **Blocked member:** Carla sees the block notice on a book's page.
- **Demo due dates:** after a fresh seed, no open loan falls due on a closed day (Torto Arado is no longer due on
  25/12).

## Unit tests

- Backend: **453 passed**. New tests cover:
  - account emails carry the library, with the new footer line;
  - the invitation's subject uses the display name;
  - the catalog names the library by it;
  - the card shows the local date for a membership made at 23:30;
  - the audit log shows choice labels (unknown values and free text unchanged);
  - the demo makes Juliana a member, names a DPO and keeps every due date on an open day;
  - a deactivated staff member loses access in an open session and keeps their account and membership.
- Frontend: **161 passed**:
  - new: the home summary tells late loans apart from those due soon;
  - updated: the consent link text and a fixture without branding;
  - typecheck, lint and build clean.

## Mass and load tests

Nothing on a hot path changed. `brand_name` is a field of the already loaded library. Account emails add one
small query for the library, and only when an email is sent (emails sent by the scheduler's daily jobs already
pass the library, so they cost nothing more). The §8.1 load test is unchanged.

## Neutral review

**APPROVED WITH CHANGES.** The fixes fit §1, §2.1, §3.2.2 and §7.4. 12 findings, all about the docs; all addressed:

| # | Finding | Done |
|---|---|---|
| 1, 2 | §7 did not back "no confirmation"; "log in as a member" needs a membership; open sessions | §7 reworded; a test pins that open sessions lose staff access; test step added |
| 3 | §3.2.2 account email list shorter than 006's | Deletion and new-role emails added |
| 4 | §7.4 display name still said "menu, header, card, PDFs and library emails" | Full list, plus what keeps the registered name |
| 5 | "Library's time zone" suggests a setting | "São Paulo time (§2.2)"; §4 card bullet too |
| 6 | Test steps missing (D10, D11, due dates, deactivation, D4 places, D1 boundary, D2 detail) | "How to test" rewritten |
| 7 | 004 outdated; README pointer; outside guide | Note in 004; README points to 004 and 006; guides updated |
| 8 | 005 still promised the footer rewording | Points to 006 |
| 9 | Library contact in account emails (LGPD) | Stated as public business contact (§3.2.2); old-address notice unchanged |
| 10 | Scheduler emails' cost | Stated: they already pass the library |
| 11 | Index | Correct; this section filled in |
| 12 | D2: tie the "não é membro" message to §2.1 | Explained under Triage |
