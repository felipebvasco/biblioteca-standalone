# 008 — Fixes from the second end-to-end browser test

Outside the roadmap: the second run of the browser test guide (guide v2), done by a browser agent on 2026-12-22
on a freshly reset demo.

## Asked

As for [006](006-test-log-round-1.md), the owner sent the test log and asked for three things:

1. Judge whether each problem found is really valid.
2. Get a second opinion from an independent agent.
3. After comparing the two, fix what is needed.

The log had 64 tests passed, 0 failed, 2 partial and 1 not tested. It listed 7 divergences (D1–D7) and some
observations.

## Triage: two independent opinions

| Item | Our verdict | Independent agent | Done |
|---|---|---|---|
| D1 A loan rule change is missing from the audit log | Bug: the event failed to save (money value not storable as JSON), silently | Bug, same cause | Fixed |
| D2 Home says "1 vence em breve" for a request waiting for pickup | Bug | Bug | Fixed |
| D3 New magazine pushed another one off the list for a minute | Bug: the cached count cut the page | Bug, same cause | Fixed (catalog, magazines, audit, every capped list) |
| D4 No "Só o maior valor é cobrado" on a damaged, on-time return | By design: shown only when there is a late fee and a damage fee to compare | By design | Guide corrected |
| D5 Long library name cut in the header | Bug (UX) | Bug (UX) | Fixed |
| D6 Dates as mm/dd/yyyy and times with AM/PM in Horários | Bug: the browser's own pickers follow its language | Bug | Fixed |
| D7 Rule profile summary starts in lowercase | Bug (copy) | Bug (copy) | Fixed |
| Obs: consent screen tab says "Início · …" | Bug | Bug | Fixed |
| Obs: refusal notice covers "Sair" | Not checked | Bug: notices drawn over the header | Fixed |
| Obs: removing someone from a line has no confirmation | Bug (UX): it cannot be undone | Bug (UX) | Fixed |
| Obs: removing a special day has no confirmation | Optional | Bug (UX), low | Fixed (same component) |
| Obs: email subjects end in "- Hub dos Livros" or the library | Bug (§3.2.2, §7.4) | Bug (§3.2.2, §7.4) | Fixed |
| Obs: blocked member sees active borrow buttons | Handled in 006 (block notice above the buttons; §6.4: browsing still works) | By design | Nothing; the notice no longer covers the header |
| Obs: legal documents are "RASCUNHO" with placeholders | By design (filled by the setup wizard, a later step) | By design | Guide notes it |
| Obs: LGPD "Começar análise" only after choosing "Em análise" | By design: the screen suggests "Respondido"; "Em análise" is optional | By design | §7.3 now says "in review" is optional; guide corrected |
| Obs: invite link opened while logged in as someone else | The link sets the invited account's password; the session already open (Olívia's) stays as it is and is not switched. Known UX gap, not covered by the requirements | By design, small UX gap | Nothing now (open item) |
| Obs: deactivated staff still logs in | By design (006) | By design | Nothing |
| Obs: Google Books daily limit | External (§5, ISBN lookup) | External | Nothing |
| Obs: "Log de auditoria consultado" not at once | By design: recorded after the page is read; same filters within 10 minutes not recorded again (§7.2) | By design | Guide corrected |

The two opinions agreed on every divergence. The independent agent added one finding we had not checked:
the red notice over "Sair" is a refusal notice, and notices were drawn at the top right, over the header.

## Done

### Backend

- **D1:** an audit event can no longer fail on a value the JSON column cannot store (money, dates):
  `record()` turns them into text first. This also fixes any other event that carried such a value.
  - A loan rule change now records only the fields that changed, each as `[before, after]`.
  - Saving the form with nothing changed records nothing.
  - If an event still cannot be saved, the action goes on and the error is written to the server log with its
    traceback ("Could not write audit event …"), as before: that log line is how D1 was found. The audit table
    holds no `loans.settings_updated` event from before this change.
- **D3:** `CappedPagination` reads each page's rows as they are now, never cut by the cached count. A count
  found short on the page is corrected from the rows. Only the number shown can lag, by up to a minute, as before.
- **Email subjects** end with the library's display name, or carry it in the middle (invitation, new role,
  membership request and approval). "Hub dos Livros" stays only in subjects sent before the setup. pt-BR
  translations updated.

### Frontend

- **D2:** the home summary counts only loans on hand as "vence(m) em breve". A request shows only as
  "aguardando retirada".
- **D5:** the header name has room by screen width (up to 480 px on large screens), and the full name shows on
  hover.
- **D6:** in Horários, the dates of a special day use the app's `DD/MM/AAAA` field. Every time (weekly hours,
  holiday hours, special hours) uses a new 24-hour `HH:MM` field (`TimeField`). The closure impact is only asked
  for once a date is complete. Horários was the only screen using the browser's pickers: the other date fields
  (sign-up and desk birth dates, Painel and Auditoria periods, block end, copy acquisition) already used the
  app's typed `DD/MM/AAAA` fields.
- **D7:** the rule profile summary starts with a capital letter ("Empréstimo de 3 dias · …").
- **Consent screen:** the tab reads "Termos de Uso e Política de Privacidade · <display name>" (§7.4) while it
  covers the page.
- **Notices** (success and refusal) show at the bottom right, so they never cover the header.
- **Confirmations:** a new `ConfirmButton` asks before removing someone from a waiting line ("Remover Ana da
  fila? A pessoa perde a posição…") and before removing a special day ("…Prazos que já foram mudados por causa
  dele continuam como estão").

### Tests

- Backend:
  - a rule change, money included, is audited with before and after; saving unchanged records nothing;
  - a title added while the count is cached is listed at once, and the count is corrected;
  - account email subjects end with the library's name.
- Frontend:
  - a request waiting for pickup is not "due soon";
  - removing from a line asks first and removes only after the answer;
  - the consent screen names the tab;
  - the 24-hour time helpers;
  - the rule summary and special-day tests now type dates as `DD/MM/AAAA`.

### Docs

[requirements](../requirements.md):

- §2.2: dates as `DD/MM/AAAA` and times as `HH:MM` (24 h), in both interface languages, whatever the browser's.
- §3.2.2: email subjects carry the library's display name.
- §3.3: a loan rule change records only what changed.
- §4.4:
  - catalog rows are always current;
  - what the home summary counts as "atrasado", "vence em breve" and "aguardando retirada".
- §5: removing someone from a line asks first.
- §7.3: "in review" is optional for a data request.
- §6.1: removing a special day asks first, and moved deadlines stay.

The manual test guide kept outside the repository (guide v2) was corrected for D4, the LGPD default status, the
audit-view rule, the draft legal documents and the new confirmations.

## Scalability

Nothing here adds a query to a busy path:

- Each page is one `LIMIT/OFFSET` query, as Django's paginator already ran. Only the cut-off point changed.
- The JSON conversion in `record()` works on a few small values.
- The changed-fields check compares values already loaded.

## How to test

Reset the demo first (`down -v`, `up -d`, `seed_demo --covers`). Then, from the browser test guide:

- **D1:** change the loan days in Regras de empréstimo; Auditoria with "Regras de empréstimo alteradas" lists it,
  with the value before and after. Saving again without a change adds nothing.
- **D2:** as Ana (the demo gives her "Duna" waiting for pickup), the home says "1 emprestado · 1 aguardando
  retirada", without "vence em breve".
- **D3:** open Acervo › Revistas, then within a minute create a magazine and reload the list: the new title is
  listed at once and no other title drops off the page (the total may lag up to a minute). The audit list and the
  other capped lists share the same pagination and are covered by the unit test.
- **D5:** on a wide screen the full "Biblioteca Comunitária Jardim das Letras" fits; hover shows it when cut.
- **D6:** with the browser in English, "+ Adicionar dia" asks for DD/MM/AAAA and the hours read 08:00–18:00.
  Typing a partial date asks nothing; once complete, the closure impact appears. Holiday and special hours also
  read HH:MM.
- **D7:** the rule profile card reads "Empréstimo de 3 dias".
- **Confirmations:** "Remover" in a waiting line and in a special day each ask first; "Cancelar" changes nothing.
- **Emails:** in Mailpit, a password reset subject reads "Redefina sua senha - <display name>", and a staff
  invitation subject reads "Você foi convidado(a) para <display name>".
- **Notices:** as Carla (blocked), try to request a book: the refusal notice shows at the bottom right and "Sair"
  stays clickable.
- **Consent screen:** as Igor (terms not accepted yet), the tab reads "Termos de Uso e Política de Privacidade ·
  <display name>".

## Unit tests

- Backend: 455 passed (ruff check, ruff format and `makemigrations --check` clean).
- Frontend: 166 passed; typecheck, oxlint (only the warning that was already there) and build clean.

## Neutral review

A docs-only reviewer read requirements, the change index, 006, 008 and the README: **approved with changes**. No
drift from the single-library, self-hosted scope. All 16 findings were applied:

- section references: the line confirmation is in §5, Google Books in §5, subjects in §3.2.2;
- §7.3 now says "in review" is optional, which backs the LGPD verdict;
- the invite-link row states what happens to the open session and is kept as an open item;
- the blocked-member row says it was handled in 006;
- a failed audit write is logged, not silent;
- the other date fields already used the app's field, and §2.2 covers both interface languages;
- §4.4 states what the home summary counts;
- the consent-tab text names the display name;
- "Unit tests" and "Neutral review" sections were added;
- "How to test" covers D3 within the cache minute, D2's starting point, notices, the consent tab, the partial date,
  the holiday hours and the invitation subject.
