# 009 — Fixes from the third end-to-end browser test

Outside the roadmap: the third run of the browser test guide (guide v3), done by a browser agent on 2026-12-22,
on a freshly reset demo, after [008](008-test-log-round-2.md).

## Asked

As for [006](006-test-log-round-1.md) and 008, the owner sent the test log and asked for three things:

1. Judge whether each problem found is really valid.
2. Get a second opinion from an independent agent.
3. After comparing the two, fix what is needed.

The log had 66 tests passed, 0 failed, 0 partial and 1 not tested (logo upload: the browser tool cannot send
files). It listed 2 divergences and some observations.

## Triage: two independent opinions

| Item | Our verdict | Independent agent | Done |
|---|---|---|---|
| D1 Auditoria note says members' logins are not shown, but the owner sees them | Bug (copy): the owner sees them by design (§7.2); the note was left from the multi-library edition | Bug (copy), same cause | Fixed: one note for owners, one for managers |
| D2 Big gap before "Privacidade na biblioteca" | Bug (layout): each card was its own grid cell | Bug (layout), same cause | Fixed |
| Obs: "Exemplar separado da fila de espera" names Fábio as who did it | Bug: an automatic action must show "Sistema" (§7.2) | Bug, same cause | Fixed |
| Obs: every member "Membro desde" the seed day, last loan earlier | Demo data bug | Demo data bug | Fixed in `seed_demo` |
| Obs: success notice covers "Salvar alterações" until it fades | Cosmetic (placement set in 008); first proposal: move notices to the top, below the header | Cosmetic; keep them at the bottom, the button is disabled after saving anyway | Nothing: a shorter time for every notice would also cut error messages short |
| Obs: guide says notices at the top right (rule 10) and bottom right (T6.13) | Guide error | Guide error | Guide corrected |
| Obs: "Administração" shows only "Biblioteca atualizada", not staff | Guide error: staff events are in "Membros e equipe" | Guide error | Guide corrected |
| Obs: "Desativar" staff asks no confirmation | By design (§7, 006) | By design | Nothing |
| Obs: blocked member sees active borrow buttons | Handled in 006 (block notice above them, §6.4) | By design; optional to disable | Nothing |
| Obs: "Entrada solicitada" with no role badge | By design (§7.2): the badge is the current role, and that person has none (request refused) | By design | Nothing |
| Obs: "Login com falha" and "Conta bloqueada" in Auditoria | By design (§3.3, §7.2) | By design | Guide notes it in T10.1 |
| Obs: BrasilAPI and Google Books unavailable in the ISBN lookup | External: Google's daily limit; BrasilAPI answered again from the container afterwards | External (BrasilAPI network error, Google 429) | Nothing |
| Not tested: logo, card photo, QR | Browser tool limit | Same | Covered by earlier unit tests; to check by hand |

The two opinions agreed on every fix. They differed only on the success notice: we kept the notices where they are,
as the independent agent advised.

## Done

### Backend

- **Automatic line service:** "Exemplar separado da fila de espera" is recorded with no person, so the log shows
  "Sistema". The member served is still shown in what the row is about.
  - Before, the event was recorded with the **member who was served** as the person who did it (here Fábio),
    although it was Juliana's return that set it off.
  - It happens after a return, a cancellation, an expired request, a member leaving the library or new copies:
    neither the member served nor the person whose action set it off "did" it.
- **Demo (`seed_demo`):** every membership now starts (`joined_at`, shown as "Membro desde" in Membros and on the
  card) 20 to 700 days before the member's first loan of the history, or before today for those with no loans.
  The account's `date_joined` moves back with it when it was later.
  - Side effect: the Painel's "new members" (§7.1, counted on the day the membership started) no longer shows every
    demo member as new; in the last 30 days it shows few or none, as in a library that has been running.

### Frontend

- **D1:** the note under the Auditoria says what the person sees.
  - Owners: "Como dono, você vê também os eventos de conta e segurança de todas as pessoas (logins, tentativas
    com falha, contas bloqueadas, Meu perfil, download dos próprios dados, exclusões de conta), a configuração
    inicial e as mudanças de Administração."
  - Managers: "…aparecem só para o dono."
  - The unused texts from the multi-library edition's platform audit were removed.
- **D2:** Minha biblioteca has two columns: address and privacy on the left, hours on the right. On a phone the
  order is address, privacy, hours.

### Docs

[requirements](../requirements.md) §7.2:

- the "Sistema" examples (a copy set aside from a waiting line…);
- the note under the log says which events the person sees.

[004](004-demo-data.md) has an "Updated by 009" note. The manual test guide kept outside the repository was
corrected:

- notices at the bottom right;
- what "Administração" holds;
- "Login com falha" and "Conta bloqueada" expected after T10.1;
- the new note under the Auditoria;
- "Membro desde" before the last loan;
- "Sistema" on the line service.

## How to test

Reset the demo first (`down -v`, `up -d`, `seed_demo --covers`, restart the frontend). Then:

- **D1:** as Olívia, Auditoria: the note says she also sees account and security events. As Marcos (manager): the
  categories "Contas e segurança" and "Administração" are not offered, and the note says those are shown to the
  owner only.
- **D2:** as Ana, Minha biblioteca on a wide window: the privacy card sits right below the address card. On a
  narrow (phone) window: address, privacy, hours, in that order.
- **Line service:** as Juliana, return a copy someone waits for (T6.4). In Auditoria, "Exemplar separado da fila de
  espera" shows "Sistema", and the member served in the row. The same after a cancellation: as Fábio, cancel the
  request he got from the line while Ana waits; the copy goes to Ana and the event shows "Sistema", not Fábio.
- **Demo:** Membros shows "Membro desde" dates before each member's last loan; a member's card shows the same date
  as Membros; the Painel (30 days) no longer counts every member as new.

## Unit tests

- Backend: 455 passed (ruff check, ruff format and `makemigrations --check` clean).
  - The line-service test now checks the event has no person.
  - The demo test checks every member joined before their first loan.
- Frontend: 167 passed; typecheck, oxlint (only the warning that was already there) and build clean.
  - New: the Auditoria note per role.
  - The library page test checks the privacy card shares the address column.

## Mass and load tests

No Locust run: nothing changes on a busy path.

Nothing changes on a busy path:

- The audit write is the same insert, without an actor.
- The note is a text chosen by role.
- `backdate_members` runs once in the demo seed: one grouped query, plus one update per demo member.

## Neutral review

A docs-only reviewer read requirements, the change index, 004, 006, 008 and 009: **approved with changes**. No drift
from the single-library, self-hosted scope; 009 only removes texts left from the multi-library edition. All 9
findings were applied:

- the "Neutral review" section added, sections in the index's order, "Mass and load tests" named as the index asks;
- §7.2 and 009 list the same triggers of the line service (a member leaving the library included);
- 009 says who was recorded before the fix (the member served);
- the owner's note also names locked accounts, account deletions and the setup, as §7.2 does;
- the demo's side effect on the Painel's "new members" is stated, here and in 004;
- "How to test" covers the phone order, a cancellation, the card date, the Painel and the manager's categories;
- the "by design" rows cite §7.2 and 008; "earlier unit tests" for the untested uploads.
