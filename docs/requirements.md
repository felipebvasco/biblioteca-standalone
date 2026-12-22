# Hub dos Livros (self-hosted edition) — Requirements

> Living document. Last updated: 2026-12-22.
> Every requirement change must be committed as `docs: ...` so the history of decisions is preserved.

## 1. Overview

Hub dos Livros, self-hosted edition (repository `biblioteca-standalone`), is a library management system for
**one private library in Brazil**. It is **not a SaaS**: the library itself (its **owner**) downloads the
software, hosts it on its own server, configures every part of it in the app and uses it only for its own
library. One installation = one library, one address, one collection (no branches).

It is derived from the multi-tenant Hub dos Livros (`felipebvasco/biblioteca-reassembled`) and keeps all of its
features (§4–§7), adapted to a single library: there is no platform, no platform admin, no library list and no
joining or leaving libraries. What the platform admin did now belongs to the library's owners (§3.1).

It is a **study project**, but the self-hosted deployment is real: production compose with HTTPS, backup and
restore, and upgrades are documented and tested (§8.2).

The system must comply with Brazilian law — especially the **LGPD (Lei nº 13.709/2018)** — and use
Brazilian data standards throughout.

## 2. Compliance and Brazilian standards

### 2.1 LGPD

- **Data minimization:** collect only the personal data listed in §4.2, each with a documented purpose.
- **Legal basis and consent:** acceptance of the Terms of Use and Privacy Policy is recorded per document version (date, time, IP address, browser); billing data processed under contract execution. See §2.1.1.
- **Data-subject rights:** members can view, correct, export (portability) and request deletion of their data.
  - Deletion requests are honored except where retention is legally required (e.g. outstanding fines); in that case data is retained only for that purpose.
  - **Deletion** (in **Meu perfil**, with the password) is blocked while the person has items on loan, unpaid or unconfirmed fines, or a staff role. Otherwise the account is deactivated at once: requests and line places are cancelled, the membership ends, every session is logged out and an email gives the date. Logging in within **30 days** cancels it (the membership comes back). After that, the daily `anonymize_deleted_accounts` command (03:30) anonymizes the account: name, CPF and email become placeholders; birth date, phone, address, photo, guardian and notices are erased; the card is revoked. Loans, fines and consents stay, no longer identifying anyone, for history and statistics; audit events keep their 1-year retention. A deliberate exception to soft delete.
- **Adolescents (15–17):** registration requires worker approval and guardian data (§4.3), processed in the adolescent's best interest (LGPD Art. 14).
- **Accountability:** an audit log records who did what and when (§3.3).
- **Soft delete only:** records are deactivated (hidden), never physically deleted, so accidental deletions can be undone. The exceptions are the audit log retention cleanup (§3.3), guardian data at 18 (§4.3), the anonymization of deleted accounts (above) and the removal of load-test data (`seed_mass --remove`, §8.1: only rows it created or that belong to the people and items it created).
- **Controller:** the library is the data controller (*controlador*). Its **privacy policy** and **data protection officer (encarregado)** are set by the owners in the app (§2.1.1, §7.3).
- **Outside services are listed and switchable:** the installation only talks to the services listed in **Administração › Integrações** (ISBN and CEP lookups, national holidays) and to the library's own SMTP server. The lookups are **on by default** (the wizard shows them) and each can be turned off (§3.2.5).
- **Security:** passwords hashed with a strong algorithm, HTTPS in production, secure session cookies, CSRF protection, no secrets in the repository.

### 2.1.1 Terms of Use, Privacy Policy and consent

- Both documents exist in pt-BR and English and are **versioned**. A published version never changes: a change means publishing a new version. The Portuguese text prevails.
- There is **one set of documents, the library's own**: no separate platform terms. A fresh installation ships with a version 1 **draft written from what the system actually collects**, with bracketed placeholders (library name, CNPJ, DPO, jurisdiction, hosting); the setup wizard fills in what it knows and the owner reviews the rest. It should be reviewed by a lawyer before real use.
- **Owners publish new versions in the app** (Administração › Documentos legais), starting from the current text. A summary of changes (in both languages) is required for every version after the first.
- **Sign-up** requires ticking "I have read and agree" with links to both documents; the versions shown are the ones recorded. People **registered at the desk** or **imported** (§10, step 7) accept the documents at their first login, like invited staff (below).
- **After a new version is published**, at their next login (or next request) people see only the summary of changes, with a link to the full text, and must **agree or log out**: the system cannot be used under terms they have not accepted. People who never accepted any version (accounts created before consent existed, staff invited by email) are asked to read the full documents.
- The API itself refuses requests (`consent_required`) until the current versions are accepted; only login/logout, the legal documents, public lookups and the library's public data, logo and tab icon (`GET /api/library/`, `/api/library/logo/`, `/api/library/favicon.png`) stay reachable.
- **Optional consents** (e.g. library news) are not collected yet; when added, each will be asked separately and be revocable. Due-date and reservation notices rest on contract execution, not consent.

### 2.2 Brazilian data standards

- **CPF:** validated using its check digits; displayed as `000.000.000-00`; used as the login identifier.
- **Dates and times:** dates are typed and shown as `DD/MM/AAAA` and times as `HH:MM` (24 hours), in the pt-BR and English interfaces alike and whatever the browser's own language (the app does not use the browser's date and time pickers, which follow that language); timezone `America/Sao_Paulo`, fixed for every installation (other Brazilian time zones are out of scope).
- **Currency:** BRL, displayed as `R$ 1.234,56`.
- **Addresses:** CEP (`00000-000`), with automatic address lookup from the CEP; Brazilian states (UF).
- **Phone:** Brazilian format `(00) 00000-0000`.
- **Age ratings:** Brazilian *classificação indicativa* (L, 10, 12, 14, 16, 18).

### 2.3 Internationalization

- The interface can be switched between **Português (pt-BR)** and **English**; pt-BR is the default.
- Code, commit messages and technical documentation are in English.

## 3. General concepts

### 3.1 Roles

| Role | Summary |
|---|---|
| Owner | Full control of the installation and the library: everything a manager does, plus staff accounts, **Administração** (§3.2.5: library data, email server, integrations, sign-up mode, public catalog, legal documents) and backups. Takes over every duty of the former platform admin. The first owner is created by the setup wizard (§3.2.4). |
| Manager | Runs the library: settings, reports, audit log, LGPD panel, branding, plus all worker features. |
| Worker | Daily operations: members, catalog, loans, returns, reservations, fines. |
| Member | Browses the catalog, borrows, reserves, manages their own data. |

There is **no platform admin**. A Django superuser exists only for the Django admin in the development compose (for
debugging) and has **no role in the app** (no staff role, no membership); the production compose does not route the
Django admin (§8.2) and the install guide creates no superuser.

### 3.2 Accounts and membership

- **One person = one account**, identified by CPF (unique).
- **Membership:** in a single-library installation, an active member account *is* the membership. There is no
  library list, no joining and no leaving: the member number and card exist from the moment the membership starts
  (adults at sign-up; ages 15–17 when staff approve, §4.3).
- **Ending the membership** is done by deleting the account in Meu perfil (§2.1), with the same rules that used to
  block leaving a library (items on loan, unsettled fines).
- **Sign-up mode** (Administração › Cadastro; owners): **open** (anyone signs up on the site and becomes a member) or
  **desk only** (only staff register members; the person gets an email link to set their password). Default: open.
- Staff can also be **members** (staff role and membership are separate).
- **Staff-only accounts** (created by invitation) hold only CPF, name and email (data minimization);
  birth date, phone and address are required when that person also becomes a member.
- The library can have **several owners**; the last active owner cannot be removed or demoted.
- Owners "reset" staff passwords by sending a reset link; nobody sees or sets another person's password.
- **Adding staff:** the owner enters the person's CPF. If an account exists, the role is granted; otherwise an account is created and the person receives an email link to set their own password.
- **Lost access to every owner account:** a documented command line recovery (`manage.py create_owner`) run on the server by whoever hosts it.

### 3.2.1 The library's registration data

Entered in the setup wizard and editable later by owners (Administração › Biblioteca): name, address (with CEP),
**CNPJ**, phone and contact email. CNPJ format (14 digits) is always checked; **check-digit validation** is on
by default and can be turned off in Administração (for test installations). Display name, color and logo are set in
Identidade visual (§7.4).

### 3.2.2 Authentication and sessions

- Login with **CPF + password**.
- **Email confirmation** is required before a visitor's first login.
- **Password reset** by email link.
- **Brute-force protection:** 5 wrong passwords lock that CPF for 15 minutes. Logins are also limited per
  client IP address (30 a minute by default, `LOGIN_RATE_PER_IP` in `.env`, to raise for a school network where
  everyone shares one public address), counted across all the server's processes.
- **Staff sessions** end after **30 minutes of inactivity**. This applies whenever the account holds any
  staff role, even while acting as a member, and "Remember me" is ignored for them.
- **Visitors** can tick **"Remember me"** to stay logged in for 2 weeks; otherwise the session ends when the browser closes.
- During development, emails are caught by **Mailpit** (a local inbox); nothing is really sent.
- **Every email** is sent as plain text plus a branded HTML version (a header with the library's display name, plus its logo and color when set, on the Hub's dark header otherwise (§7.4), a button to the app, the library's name, phone and email in the footer, and the line "Enviado pelo Hub dos Livros, o sistema da biblioteca"). This includes the account emails (sign-up, password, email change, account deletion, staff invitation and new staff role), since there is one library per installation; only an email sent before the setup creates it carries the Hub look alone. **Subjects** end with the library's display name ("Redefina sua senha - Biblioteca X"), or carry it in the middle ("Você foi convidado(a) para Biblioteca X"); "Hub dos Livros" appears in a subject only before the setup. The footer shows only the library's registered contact (phone and email, §3.2.1), which is public, so it should be a business contact, never a person's private one. The email is in the recipient's language: the one saved in **Preferências** (set from the sign-up language and whenever the person switches language while logged in), pt-BR otherwise. Guardians, who have no account, get pt-BR.
- **Scheduler:** a `scheduler` service runs the daily jobs: request expiry (00:10), backup (02:00, when turned on, §8.2), turning-18 cleanup (03:00), anonymizing deleted accounts (03:30), audit log pruning (04:00), the daily emails (08:00) and the yearly national holidays load (2 January, and at start-up when the year is missing); emails that failed are retried every 15 minutes. All times are São Paulo time. Jobs whose time already passed run when it starts; all of them are safe to run again.

### 3.2.3 Navigation

- Menus show **only features that already exist**; items are added as features are built.
- There is no library switcher: staff who are also members switch between the staff view and their member area.

### 3.2.4 Installation and setup wizard

- The owner downloads a release, copies `.env.example` to `.env`, fills in **infrastructure only** (database
  password, secret key, domain, HTTPS email; optionally the per-IP login limit `LOGIN_RATE_PER_IP`, §3.2.2, which
  depends on the network in front of the server) and runs `docker compose up`. Nothing else is configured in files.
- **First access** opens the **setup wizard** (`/setup`) while the installation has no owner; every other page
  redirects to it, and the API refuses everything except the wizard and health check. To stop a stranger from
  claiming a freshly started server, the wizard asks for a **one-time setup code** printed in the backend log
  (and shown by `manage.py setup_code`).
- Steps (each validated; back and forth allowed; nothing is saved until the end, except the email test):
  1. **Language** (pt-BR / English) and **setup code**.
  2. **First owner:** name, CPF, email, password (same password rules as sign-up). The email is confirmed later.
  3. **Library:** name, CNPJ, address (CEP lookup), phone, contact email; the outside lookups (§3.2.5), on by default.
  4. **Email server (SMTP):** host, port, security (STARTTLS/SSL/none), user, password, sender; **Send test email**.
     Can be skipped with **Configurar depois**. **Without a working SMTP server:** every email waits in the outbox and
     is sent once SMTP works; owners see a warning banner; **open sign-up cannot be turned on** (it needs email
     confirmation), so sign-up stays desk only; staff and desk registrations are still created, and their "set your
     password" links wait in the outbox. The owner's own email is confirmed once SMTP works.
  5. **Main rules:** loan length, renewals, items per member, pickup window, reservations limit, default replacement
     value, fine speed (pre-filled with the defaults of §6), opening hours.
  6. **Sign-up and catalog:** sign-up mode (§3.2), public catalog on/off (§4.4).
  7. **Legal documents:** the Terms and Privacy drafts with the library's data filled in, the DPO (name, email,
     optional phone); the owner reads and publishes version 1 (required).
  8. **Summary** → **Concluir**: everything is saved in one transaction, the owner is logged in, and the wizard
     disappears for good (`/setup` then returns 404). Recorded in the audit log.

### 3.2.5 Administração (owners only)

All installation settings live in the database and are edited in the app; each change is audited (secrets never logged).

- **Biblioteca:** registration data (§3.2.1).
- **E-mail:** SMTP server, sender name and address, **Send test email**; outbox status (sent / failing, last error).
  When emails keep failing for an hour, owners see a banner in the app. The SMTP password is stored encrypted with a
  key derived from the secret key and never shown again (only replaced); after the secret key changes it must be
  typed again (the app says so).
- **Integrações:** each outside service can be turned off: ISBN lookup (BrasilAPI, Google Books with optional API
  key, Open Library), CEP lookup (ViaCEP), national holidays (BrasilAPI; computed locally when off). CNPJ check-digit
  validation on/off.
- **Cadastro e catálogo:** sign-up mode (open / desk only), public catalog on/off.
- **Documentos legais:** Terms of Use and Privacy Policy versions (§2.1.1) and the DPO (§7.3).
- **Equipe:** staff accounts and roles (moved here from the former library staff page; same rules).
- **Sistema:** version installed, database size, **daily backup on/off and how many to keep** (default off, 14), the
  last backups found with their size, and the commands to back up, restore and upgrade (§8.2).

### 3.3 Audit log

Every create, update, deactivate and reactivate action, plus sensitive reads, records who, what and when.

- Each event stores the actor, action, target record, IP address, browser (user agent) and non-sensitive details (e.g. a role change's before/after). Passwords and tokens are never logged.
- Recorded today: logins, failed logins (with the attempted CPF), lockouts, logouts, registration, email verification, password reset requests and changes, terms accepted, legal documents published, setup completed, Administração changes, staff added/updated/sent a password link, memberships started and ended, report and list exports (`reports.exported`), opening the audit log (`audit.viewed`). A change to the loan rules records only the fields that changed, each with its value before and after; saving with nothing changed records nothing. Reads of members' personal data are recorded on the Approvals, Membros, Empréstimos and Balcão screens, an item's waiting line, every Multas list, the card view and the dashboard's overdue list, each time with the ids of the people listed (and only when the list is not empty). The same list shown again to the same person within a minute (a reload, the tab coming back into focus) is recorded once.
- **Append-only:** the application never edits or deletes events (apart from the retention cleanup and `seed_mass --remove`, which deletes the events of seeded people and data only). They are visible read-only in the Django admin and in the app's **Auditoria** pages (§7.2).
- **Retention: 1 year**, then deleted by the daily `prune_audit_log` command. The Marco Civil da Internet (Law 12,965/2014, Art. 15) requires keeping access records for at least 6 months.
- Behind a reverse proxy in production, the proxy must pass the real client IP so access records are accurate.

### 3.3.1 Visual identity

- **Name and logo:** "Hub dos Livros", with an open book beside the name, is the software's default look. It shows in the setup wizard, before the library is known, and as the credit at the bottom of every page. The book inside a round badge is the tab icon only when the library has neither a logo nor a color (§7.4).
- **Classic, warm look:** Lora (serif) headings, Nunito body text, rounded shapes, soft shadows. Fonts are bundled with the app, never loaded from Google (no visitor IPs sent to third parties).
- **Light and dark themes** with an animated sliding switch in the header. It starts from the device's setting and remembers the choice.
- **Palette** (all text pairs pass WCAG AA 4.5:1; form-field borders 3:1):

  | Role | Light | Dark |
  |---|---|---|
  | Background / surfaces | Soft Blush `#FDE8E9` / `#FFF7F7` | Shadow Grey `#1F2232` / `#2A2E42` |
  | Text / secondary text | Shadow Grey `#1F2232` / Blue Slate `#596475` | Soft Blush `#FDE8E9` / Pastel Petal `#E3BAC6` |
  | Buttons | Deep Rose `#8E5F5B`, white text | Salmon `#E88873`, dark text |
  | Links, highlights | Terracotta `#A94E3C` | Salmon `#E88873` |
  | Notices, badges | Lilac `#BC9EC1`, Powder Blush `#E0AC9D` | same |

- **Due-date countdown colors:** sage (3+ days), honey (1–2 days), brick red / coral (due today or overdue, with a pulsing icon). Each level also has its own icon and label, never color alone.
- **Motion:** pages fade in, actionable cards lift on hover, buttons react to hover and clicks. All motion is turned off when the device asks for reduced motion.
- **Branding:** the library's display name, logo and color replace the Hub's in the header, the login and sign-up cards, the browser tab (title and icon), emails, the card and PDFs. The "Hub dos Livros" credit at the bottom stays (§7.4).

### 3.4 Soft delete

Records carry an active/inactive flag. Deactivated records are hidden from normal views and can be reactivated.

## 4. Visitor (member)

### 4.1 Registration

- Self-registration on the site (when the sign-up mode is open, §3.2), or in-person registration by staff (always).
- **All personal data fields (§4.2, except the photo) are required at sign-up.** The address is filled in automatically from the CEP.
- Adults need no approval.
- **Ages 15–17:** allowed with a legal guardian's details (§4.3). They can sign up and log in right away; their **membership** needs staff approval.
- **Under 15:** not allowed.

### 4.2 Personal data collected

| Field | Required | Purpose |
|---|---|---|
| Full name | Yes | Identification |
| CPF | Yes | Login, billing |
| Birth date | Yes | Minor detection; age-rating restrictions |
| Address (with CEP) | Yes | Billing |
| Phone | Yes | Due-date warnings |
| Email | Yes | Due-date warnings and notifications |
| Profile photo | No | Profile picture only |

Members edit their **own** personal data; staff cannot edit it.

### 4.3 Minors (15–17)

- **Guardian data** collected at sign-up: full name, CPF, phone, email and relationship (mother, father, legal guardian, other). The guardian must be another person (different CPF and email) and has no account of their own.
- **The membership is a request.** Any staff member (worker, manager or owner) approves it after meeting the guardian, ticking "the guardian authorized this in person and showed an ID document", or refuses it with a reason. The member is emailed the reason and may ask again later. Until approved they can browse the catalog but not borrow or reserve. A minor registered at the desk by staff is approved in the same step.
- Staff see pending requests on an **Approvals** page, with a count badge in the menu. It shows only what approval needs: the minor's name, CPF, birth date, email and phone, and the guardian's details. Viewing it is recorded in the audit log as a personal-data read.
- **Emails:** approval goes to the member and the guardian. The guardian also gets the **late reminders** and **every fine email** (charged, 4-week, 8-week, paid, waived); warnings before the due date, receipts and line arrivals go only to the minor. A minor turning reminders off does not stop the guardian's copies.
- Fines from a minor's account are billed to the guardian (marked on the fine); staff contacting about an unpaid fine see the guardian's phone and email.
- Minors cannot borrow books whose age rating is above their age.
- **Turning 18:** the account becomes a regular adult account automatically (age is computed from the birth date). A membership request still pending is approved automatically, since no approval is needed anymore. The daily `end_guardianships` command **deletes the guardian's data** (data minimization), except while fines billed to the guardian are unpaid or awaiting confirmation; it is deleted on a later run once they are settled. This is a deliberate exception to soft delete.

### 4.4 Features

- **Catalog lists** (books, magazines) show 24 per page and count up to 2,400 results; past that the screen asks
  for a narrower search or a filter. The count of a given search is kept for up to a minute (the titles and
  their free copies are always current: a title added within that minute is listed at once, and a count found
  short on the page is corrected from the rows shown).
- **Public catalog** (Administração, owners; on by default): anyone can browse the catalog, the library page (hours, holidays, DPO) and item pages without logging in. When turned off, browsing needs a login. Requesting, reserving and everything personal always need a logged-in member.
- The catalog has two sides, **Livros | Revistas**, each listing only its own type. Search by title, author, publisher, ISBN/ISSN, cover headline and genre; filter by genre, age rating and "available now". A magazine's page lists its issues, newest first, each with its availability; loans are per issue.
- **Book page:** full details plus the number of copies available.
- Books rated above a minor's age stay visible with the label **"Não disponível para a sua idade"** and no borrow or reserve button.
- **Becoming a member from the catalog:** anonymous visitors see "Entrar para pedir" (and "Cadastre-se" when sign-up is open) in place of the borrow button; members aged 15–17 awaiting approval see that it is pending, or why it was refused.
- **Borrowing starts in the app:** "Pedir empréstimo" on a book or magazine issue holds the first available copy until the end of the pickup window (default: the next day). Staff confirm the pickup at the counter; a request not picked up in time expires and the copy is free again. Members see why they cannot borrow (not a member, no copy free, age rating).
- **Meus empréstimos:** tabs **Atuais | Na fila | Multas | Histórico**; current requests and loans with a due-date countdown (sage 3+ days, honey 1–2 days, brick due today or late, with a pulsing icon), and a history tab. A summary on the home page shows the counts and the most urgent item. Loans on hand are "atrasado" past the due date and "vence(m) em breve" when due today to 2 days; a request waiting for pickup counts only as "aguardando retirada".
- **Renew online, up to and including the due date.** After the due date the book must be returned and borrowed again. Members with an overdue item cannot request or renew anything until they return it.
- **Join the waiting line** for a book or magazine issue with no copy free, see their **own place in line** ("Você é o 2º da fila") and why they would be skipped right now, and leave the line at any time (see §6.2).
- Loan history.
- **Multas tab:** their fines (item, reason, days late, amount, status), with **Pagar online** (simulated — see §6.5). A late loan shows the fine accrued so far (payable after the return), and the home page warns about unpaid fines with a link to the tab.
- **Email notices** (also shown in the app where relevant):
  - Daily at 08:00: **due in 2 days**, **due today** (with whether it can be renewed online), **late** the day after the due date and then **weekly until returned**, each with the fine so far.
  - Events: **request ready** (pick up by…), **request expired**, **your turn in the line** (pick up by…), **return receipt**, or instead the **fine charged** when the return or loss caused one, and **fine paid** or **waived** (with the reason).
  - Fines unpaid for **4 weeks** and **8 weeks** (§6.3).
  - Each notice goes out once; a missed day is caught up. An email failure never undoes the action and is retried the next time.
- **Preferências** (in every menu): language, and a switch that turns off **reminders and receipts** (due dates, late reminders, receipts, request ready/expired). Line arrivals, fine emails and account emails are always sent.
- **Meu perfil** (in every menu): personal data read-only (name and birth date change only at the library desk, with an ID; the CPF never changes); phone and address editable; a new email takes effect only when the link sent to it is opened (the old address is told); **Baixar meus dados** as a readable PDF or JSON (portability), with everything kept about the person, including their access records; **Excluir minha conta** (see §2.1). Each change, download and deletion step is audited (field names only, never values).
- **Digital library card** (**Carteirinha**): one per member, created when the membership starts (for members aged 15–17, when staff approve). It shows the library, the name, an 8-digit member number, the member since date (the day in São Paulo time, §2.2), a live status (Ativo / Bloqueado) and a QR code holding the number. Never the CPF. It can be downloaded as a PDF at real card size, to print.
  - **Photo (optional):** added only by the member, after ticking a consent box; they can remove it at any time. Without one, the card shows the initials. Photos are re-encoded (no location or other metadata) and kept in private storage, shown only to the member and to staff. When a member aged 15–17 adds one, the guardian is emailed and can ask for its removal.

## 5. Worker

- Register members in person; approve or refuse membership requests from members aged 15–17 (§4.3).
- Block and unblock members. **Cannot edit members' personal data.**
- Register books and magazines and their individual copies (*exemplares*).
- **Magazines:** a magazine title with its issues, each issue with its own copies. No free service looks magazines up by ISSN, so staff type the title in once (the ISSN is optional, checked for typos with its check digit, and unique). Issue: number (free text, e.g. "482" or "Edição especial"), year, optional month, optional cover headline, cover photo and notes. The **age rating is set on the magazine** and applies to every issue.
- **ISBN lookup:** on entering an ISBN (10 or 13 digits, validated and stored as ISBN-13), fetch title, subtitle, authors, publisher, year, pages, language, synopsis, cover and, when Open Library has it, the CDD number, asking **BrasilAPI → Google Books → Open Library**. The first service that knows the book wins; later ones only fill empty fields. Each field shows which service it came from until edited. Fill in manually if none find it. The worker reviews before saving. Results are cached for a day, but only 10 minutes when a service failed (e.g. Google's daily limit), and the form then says which service couldn't be reached and that data may be missing. Without a Google Books API key (Administração › Integrações), Google's free daily limit is shared and runs out; a free key gives the installation its own limit. Each service can be turned off there.
- **One record per book:** an ISBN appears once in the catalog.
- **Age rating** (*classificação indicativa*: L, 10, 12, 14, 16, 18) is **required** and always chosen by staff: the services do not provide the Brazilian rating. When Google marks a book as adult content, the form suggests 18.
- **Genres:** several per book. A standard list (Romance, Aventura, Policial, Suspense, Terror, Fantasia, Ficção científica, Drama, Humor, Poesia, Biografia, História, Autoajuda, Religião, Infantil, Juvenil, Didático, Quadrinhos) plus magazine topics (Ciência, Tecnologia, Esportes, Notícias e Atualidades, Moda, Culinária, Games, Variedades, Negócios, Saúde, Viagem), shared by books and magazines, plus genres the library's **managers and owners** add. The lookup suggests genres from the services' categories; staff confirm.
- **Shelf location** (typed by staff) and optional **classification** (CDD/CDU).
- Optional **replacement value** (R$) per book or magazine (one value for all its issues), the base for late, damage and loss fees; empty uses the library's default (§6.3).
- **Covers** are downloaded once and stored by the installation, never loaded from third-party servers in visitors' browsers (their IPs would leak). Staff can upload their own photo; every image is re-encoded (JPEG, max. 600×900), which also strips metadata such as GPS location.
- **Copies:** each gets a **registration number** (*número de tombo*) assigned automatically, **in sequence without gaps** (000001, 000002…), one sequence for books and magazines alike, plus condition, acquisition (purchase, donation, other) and date.
- **Circulation desk (Balcão):** requests waiting for pickup and overdue loans (the 30 most urgent of each, with
  the totals and a link to Empréstimos, which lists them all); find a member by name or CPF (their open loans and requests) or a copy by registration number; confirm pickups, cancel requests and register returns with on-screen buttons (no barcode scanner). Opening a member's panel is recorded as a personal-data view.
- **Empréstimos page:** every open loan and request of the library in one table, most urgent first (by due date, or pickup deadline for requests), with filters (all, on loan, waiting for pickup, due within 2 days, overdue) and their counts, search by member, CPF, title or registration number, and the pickup/return buttons in each row. **Exportar CSV / Exportar PDF** download the list with the filter and search on screen (all staff roles): member name and card number, item, registration number, status, pickup date, due date (or pick-up-by date) and days late; never CPF or contact data. The CSV uses ";" and UTF-8 so Excel in Portuguese opens it directly, and text that looks like a formula is stored as text. Each export is recorded in the audit log (filter and member ids; the search text is not logged, as it may hold part of a CPF).
- **Condition check at every pickup and return:** the form starts with the last condition found; each copy keeps a **condition history** (registration, each pickup and return, staff changes) showing when it changed, who recorded it and on whose loan.
- **Cannot renew loans on behalf of members.**
- **Filas page:** every book and magazine issue with people waiting, longest wait first, 50 per page, with search. Each shows how many are waiting, since when, its copies (free, on loan, waiting for pickup, unavailable) and the next expected return. Clicking one opens its line in a pop-up (full screen on phones).
- See the **whole waiting line** of a book or issue (in order, with who can't take a copy right now and why) and remove someone from it (after confirming: the person loses their place). A copy set aside from a line is picked up like any other request; staff see no difference.
- **Blocking members** from their Balcão panel (see §6.4).
- **Membros page** (all staff roles): every active member with search by name or CPF, and filter chips with counts
  (the counts are kept for up to a minute; the rows are always current):
  - **Todos**, **Ativos** (a loan picked up within the chosen period), **Inativos** (none in that period), **Atrasados**, **Multas em aberto** (unpaid or awaiting confirmation), **Bloqueados** and **Menores**.
  - One box sets the period for both Ativos and Inativos: 3 months by default, or 6 or 12.
  - Sortable columns: all-time loans (picked up) and reservations (places taken in a waiting line), last loan and member since. These totals are kept on the membership as loans and lines happen; `manage.py rebuild_member_totals` recounts them after data was loaded outside the app.
  - Clicking a name opens the Balcão panel in a pop-up.
  - Viewing a page of members is recorded in the audit log as a personal-data view.
- **Fines at the desk:** the member's panel in the Balcão lists their unsettled fines, with **Registrar pagamento** (cash, Pix or card), **Confirmar pagamento** for simulated online payments, and **Perdoar** (waive, with a required reason kept in the audit log). No partial payments.
- **Multas page:** the library's fines with filters and counts: awaiting confirmation, unpaid, unpaid **+4 weeks**, unpaid **+8 weeks**, and paid/waived; search by member or CPF; the total owed. The +4 and +8 weeks lists show the phone and email to contact (the guardian's for fines from a minor's account); showing them is recorded as a personal-data view. The 4- and 8-week emails go out automatically; calls are made manually.
- Mark copies as damaged, lost or under repair.
- **Digital cards at the desk:** the Balcão search also finds a member by card number, typed, read by a USB barcode reader, or scanned with the camera (**Ler QR**; decoded in the browser). The member panel (in the Balcão and in the Membros pop-up) shows the photo and the card number, with **Ver carteirinha** (the card exactly as the member sees it, with its PDF to print for them; opening it is recorded as a personal-data view), **Gerar novo número** (for a lost phone or a leaked card: the old number and QR stop working at once) and **Remover foto** (for an unsuitable photo). Both are recorded in the audit log. Staff cannot add or change a photo.
- Cannot physically delete records (deactivate only).

## 6. Library rules (configurable)

### 6.1 Loan rules

- Configured on the library's **settings page** (Configurações) by owners and managers: **loan length** (default 7 days; each renewal adds the same), **online renewals** (default 1), **items per member** (loans plus requests waiting for pickup; default 5), **days to pick up a request** (default 1) and the **fine speed** (days late until the fine reaches the replacement value; default 30). This is the library's **general rule**.
- **Opening hours** (Configurações; owners and managers): each weekday is closed or open with an opening and a closing time. Libraries start Monday to Friday, 8h–18h. Due dates and pickup deadlines that fall on a day the library is closed (a closed weekday, a holiday or a closure) move to the next day it opens; a library open on Saturdays has Saturday deadlines.
- **Holidays and special days:** Brazilian national holidays are loaded automatically from BrasilAPI once a year (computed locally if it cannot be reached) and start closed; the library can open on any of them with that day's own hours. The library also adds its own days (one day or a date range, with a reason) as *closed* or with *special hours*: city and state holidays, recesses, closures, shorter days. Before a closure is added, the form says how many returns and pickups fall in it and to which day they move. Removing a special day asks first; deadlines already moved because of it stay where they are.
- When the schedule changes, open loans and pickup requests whose deadline now falls on a closed day move to the next open day, and each person is emailed the new date (not optional). Deadlines are only ever moved later, never earlier: removing a closure keeps the dates already moved. Changes are recorded in the audit log.
- The **library page** shows whether it is open now (and until when, or when it opens next), the weekly hours and the upcoming holidays and special days, each closed or with its hours.
- **Rule profiles** (Configurações › Perfis de regra; owners and managers): named rules such as "Lançamento" or "Obra rara". Each sets the loan length, online renewals and fine speed, each either *same as the general rule* (follows later changes to it) or a custom value, or makes its items **reading at the library only** (not lent). Staff pick the general rule or a profile on each **book** and each **magazine title** (it covers all its issues and copies). Deleting a profile puts its items back on the general rule (the profile is deactivated, not erased).
  - Rules are **fixed at pickup**: changes apply only to new loans; a loan keeps its length, renewals and fine speed until returned.
  - Making items reading-only (a profile switched to it, or an item moved to such a profile) **cancels their requests waiting for pickup and their waiting lines**, with an email to each person; the forms say beforehand how many. Loans already picked up go on until returned.
  - Members see in the catalog only what differs from the general rule (e.g. "Empréstimo de 3 dias · sem renovação"); reading-only items show **Consulta local** and **Leia na biblioteca** instead of the borrow button, and the *Disponíveis para empréstimo* filter leaves them out.
  - Every profile change is audited.
- A copy cannot be deactivated while it is on loan or held for someone.
- **Ending a membership** (account deletion, §2.1): items on loan and unsettled fines (unpaid or awaiting confirmation) block it. Requests waiting for pickup and places in line are cancelled; the confirmation dialog says what will be cancelled.

### 6.2 Reservations

- A member joins the **waiting line** for a title (a book or a magazine issue, not a specific copy) only when no copy is free; otherwise they request it directly.
- **Limit:** reservations have their own limit (**default 3**, configurable on the settings page, 0 = no reservations); they do not count toward the items-per-member limit. Members with an overdue item or an unpaid fine cannot join a line.
- **When a copy becomes free** (a return, a cancelled or expired request, copies added or repaired) it is **held automatically for the first person in line who can borrow it**, as a normal pickup request with the usual pickup window (default 1 day). If it is not picked up in time, it goes to the next person.
- **Whoever cannot borrow at that moment** (at the item limit, an overdue item, the age rating) is **skipped but keeps their place**, and gets the next copy once they can borrow again. Members whose account was deleted lose their place; reservations for items removed from the catalog are cancelled.
- **Nobody jumps the line:** a direct request first serves the people in line.
- **No online renewal while someone is waiting** for the title.
- Members see only their own position; staff see the whole line and can remove someone from it.
- A worker confirms the pickup, as for any request.

### 6.3 Fines

- **Replacement value:** each book or magazine may have its own; otherwise the library's **default replacement value** (settings page, default R$ 50,00) applies.
- **Late fee:** the replacement value divided by the rule's **fine speed** (30 days by default) **per calendar day late**, capped at the replacement value (reached after that many days). While the item is late the member and staff see the fine accrued so far; it becomes payable **only once the item is back**.
- **Damage or loss:** when a return is registered as *Danificado* or *Extraviado*, staff are asked **"Cobrar taxa de reposição?"** with the replacement value pre-filled and editable. *Extraviado* ends the loan as **lost**, marks the copy lost and stops the late fee; with no amount given, a loss charges the replacement value.
- **One charge per loan:** the **highest** of the late fee and the damage or loss fee (not the sum). The return dialog previews it.
- Statuses: *em aberto* → *aguardando confirmação* (paid online) → *paga*, or *perdoada* (waived by staff with a reason).
- **Emails for unpaid fines** (also to the guardian for fines from a minor's account): after **4 weeks**, a reminder that a month has passed since the fine; after **8 weeks**: *"Sua multa de R$ X está em aberto há mais de 8 semanas. Se não for paga, a biblioteca poderá adotar as medidas legais cabíveis."* Staff also use the +4 and +8 weeks lists on the Multas page to call; SMS/WhatsApp come later.
- Every charge, payment, confirmation and waiver is recorded in the audit log.

### 6.4 Blocking

- **Unpaid fines** block requesting, renewing and joining waiting lines (a fine paid online and awaiting confirmation does not), and deleting the account (until confirmed).
- **Staff blocks:** any staff member (worker, manager or owner) can block a member from the member's panel in the Balcão, with a **required reason** (up to 500 characters, shown to the member) and an **optional last day** (empty = until lifted). Any staff member can **lift it early**.
  - The effect is the same as unpaid fines: no requesting, renewing or joining waiting lines. Browsing and returning items still work. Places in line are kept (the person is skipped while blocked), and copies free at that moment are handed to them when the block is lifted.
  - A block ends after its last day, or when lifted. It is kept as history: the panel shows the active block (reason, until when, by whom) and up to 5 earlier ones.
  - The member sees a banner with the reason and end date on Meus empréstimos and on the catalog. They are emailed when blocked and when the block is lifted (the guardian too, for members aged 15–17). Blocks and lifts are recorded in the audit log.

### 6.5 Payments

- **First version:** the member clicks "Pagar online", the fine becomes *aguardando confirmação* (no money moves), and a worker confirms it as paid. Counter payments are registered by the worker with the method (cash, Pix, card). No partial payments.
- **Later (out of scope):** a real payment provider; it would replace the worker confirmation step.

## 7. Manager and owner

| Feature | Owner | Manager |
|---|---|---|
| Create, edit and deactivate staff accounts (deactivating removes the staff role at once, open sessions included, with no confirmation step since it is undone with Reativar; the person keeps a regular account and their membership, if any); reset their passwords | ✓ | |
| Administração (library data, email server, integrations, sign-up mode, public catalog, legal documents, system) | ✓ | |
| Library settings (loan rules, fines, pickup window, opening hours, holidays) | ✓ | ✓ |
| All worker features | ✓ | ✓ |
| Dashboard and reports (active and overdue loans, most borrowed, fine revenue, new members), PDF/Excel export (§7.1) | ✓ | ✓ |
| Audit log viewer | ✓ | ✓ |
| LGPD panel (data requests; sees the DPO and acceptance counts) | ✓ | ✓ |
| Publishing legal documents, editing the DPO | ✓ | |
| Branding (logo, name, colors) | ✓ | ✓ |

Workers **cannot** see the dashboard or reports.

### 7.1 Dashboard and reports (Painel)

- **Painel** in the menu of owners and managers. **Period:** 7 days, 30 days (default), this month, last month, this year, or a custom range (up to today, at most two years). Each period is compared with the one before: rolling and custom periods with the same number of days right before; "this month" with the same days of the previous month; "last month" with the month before; "this year" with the same days of last year.
- **Cards:** active loans now, overdue now (share of active), pickups in the period, fine revenue (with the amount outstanding now and the amount waived in the period), new members; each with its change against the previous period.
- **Charts** (per day up to a month, per week up to a quarter, per month beyond): pickups (this period and the previous one, lined up step by step from each period's start), fines received at the counter (cash, Pix, card) and confirmed online, new members (adults and ages 15–17). Revenue counts when the money is confirmed, never a pending online payment.
- **Most borrowed:** top 10, all items, books only or magazine issues only.
- **Overdue now:** member name, card number, item and registration number, due date, days late and fine so far; never CPF or contact data. 50 per page. It is loaded separately from the numbers and once per visit (and per page turned), and each page opened is recorded as a personal-data view when it lists anyone. If it fails to load it shows its own error, apart from the numbers; while a period loads or after it fails, the old numbers are hidden and the exports are disabled.
- **The numbers are kept for 5 minutes** per period (about 25 sums over up to a million loans): the screen says
  when they were taken ("números de 14:05, atualizados a cada 5 minutos"), the same for everyone who opens it
  in that time. The overdue list is always current.
- **Exportar PDF** (summary, top 10, revenue by payment method, overdue list; for printing) and **Exportar Excel** (one sheet per topic, with real numbers, dates and R$ formats), in the person's language. Both carry the LGPD notice that they contain personal data (at the end of the PDF and of the Excel summary sheet), and every download is recorded in the audit log (`reports.exported`, with format, period and member ids).
- A member counts as new on the day their membership started (approval day for ages 15–17).

### 7.2 Audit log (Auditoria)

- **Auditoria** in the menu of owners and managers (not workers): the library's events, newest first, 50 per page, kept for 1 year. **No export**: the log can only be viewed in the app. The count stops at 10,000 ("more than 10,000 records: use the filters"), since a year of a large library holds a million events, and is kept for up to a minute (new events appear at once). No other count, money total or menu badge is cached.
- **Filters:** from/to dates (São Paulo days), category (loans and waiting lines, fines, catalog, members and staff, personal data and privacy, settings and opening hours, reports and audit; for owners only also accounts and security, and Administração), action within the category, and the person who acted (by name). The action menu offers only the actions the person may see.
- **Each row:** date and time, who (with their current role in the library, or "Sistema" for automatic actions, such as a copy set aside from a waiting line after a return, a cancellation, an expired request, a member leaving the library or new copies; the member served is shown in what it is about), the action, what it is about (book and registration number, member, fine…), a summary, and the IP. Opening a row shows every detail in words (amounts in R$, condition, days and hours, fields changed with before → after, members listed, browser and record number), in the person's language. An event listing many members (an export of 20,000 loans) names the first 20 and says how many more; the record keeps them all.
- **Owners see every event**, including account and security events (logins, failed logins, lockouts, Meu perfil changes, data downloads, account deletions), setup and Administração changes: the library is the controller and answers for them. **Managers see the library events** (the categories above, including legal documents published and DPO changes, which
they need to handle data requests) but not account/security events nor Administração changes (the library's
registration data, the setup, and the Administração settings). The note under the log says which of the two the person sees.
- **Opening the log is recorded** (`audit.viewed`, with the filters used): turning pages or repeating the same filters within 10 minutes adds no record; any other filter (another person searched) does.
- Recorded library events now also include data requests made and updated, legal document versions published and DPO
  changes (each person's acceptance is an account event, seen by owners). Opening the LGPD request list or a request is a personal-data read.

### 7.3 LGPD panel

**LGPD** in the menu of owners and managers (badge: open requests). Two tabs:

- **Requests (Pedidos):** members' requests about their data. Types: every LGPD art. 18 right (confirmation, access, correction, anonymization/blocking/deletion, portability, deletion of consent-based data, sharing, consequences of not consenting, revocation of consent) plus objection. Any person with an account may ask, staff included. During the 30-day window of an account deletion logging in
cancels the deletion (§2.1), so a person who wants to keep the deletion going writes to the DPO by email (shown on the public library
page), as after anonymization; one open request of each type at a time. The description is optional for confirmation, access, portability, sharing and consent information (art. 18 § 3) and required for the others.
  - Status: received → in review → answered or refused. "In review" is optional: a request can be answered or refused straight from received, and the screen suggests answering. Answering or refusing needs a text; drafts can be saved without sending. The member gets an **email at every change** (in their language; answer emails name the DPO).
  - **15 days** to answer, shown as a countdown (art. 19 II sets it for confirmation and access; the system uses it for every type). Filters: open, due within 3 days (or late), closed, all.
  - A manager or owner who is also a member cannot handle their own request.
  - Name, CPF, email, phone and address are corrected by the member in Meu perfil; the answer can point there.
- **Encarregado (DPO):** name and email required, phone optional (owners edit it in Administração; managers see it here). Shown on the library page, in the sign-up form, in the legal documents and on the member's privacy page.
- The privacy policy is the library's only policy (§2.1.1); the panel shows how many members accepted the version in force. **Data requests are never blocked**, not even by terms not yet accepted.

Members reach **Privacidade** from their menu and the library page: request form, their requests with answers, the DPO and the documents. Data download and account anonymization include data requests (anonymization blanks their texts and closes open ones).

### 7.4 Branding (Identidade visual)

**Configurações › Identidade visual**, for owners and managers (other staff, members and anonymous visitors see the result, not the tab):

- **Display name:** up to 60 characters; blank = the registered name. It is the name shown everywhere the library is named for its readers and staff: header and browser tab, page subtitles, Minha biblioteca, the catalog and magazine lists, the library shown on loans, line places and fines, the card, PDFs and **every** email (account and staff emails included). Legal records keep the registered name: the personal data download (§2.1), the legal documents and the Dados da biblioteca form that edits it.
- **Logo:** PNG, JPG or WebP up to 1 MB, from 64 to 4096 px a side; no SVG. The server checks the real content (only those decoders run), applies the photo rotation and re-encodes it as a PNG of at most 512 px, without metadata (EXIF, XMP, color profile). Served by a public, versioned URL (emails load it with no login).
- **Primary color:** one color; ten shades are generated (the chosen color is shade 6). For each mode the shade used is picked so text passes WCAG AA 4.5:1 (white text in light mode, dark text in dark mode); a color is never refused, a too-light one shows a warning and uses a darker shade of itself. The screen lists the contrast checks and previews light and dark. **Voltar ao padrão do Hub** resets only the color.
- **Where it applies:**
  - the whole app, including the login, sign-up and public catalog pages (buttons, links, menu highlight, badges);
  - the header and the login and sign-up cards, which **always** show the library: its display name, with its logo,
    or its initials when there is no logo (on the same contrast-checked shade and text color as the buttons; the
    Hub's color when the library has none). "Hub dos Livros" stays small at the bottom of every page as the
    software's name (always shown);
  - the **browser tab**: the title is "Page · display name" (e.g. "Acervo · Biblioteca Central", "Entrar ·
    Biblioteca Central"). The page part is the page's menu or form name in the interface language; a page with no
    such name (e.g. not found) shows the display name alone. The icon is made from the logo, on a white rounded
    square, at 32 px for the tab and 180 px for a phone's home screen (public, versioned URL; drawn once per logo
    version, an old version redirects to the current one). Without a logo it is the initials, white on the library's
    contrast-checked shade; with neither a logo nor a color, the Hub's book;
  - the digital card and its PDF, the dashboard and loans PDFs, and **every email** (always headed by the display
    name, as the app header is).

  The app background and status colors (late, due soon, paid) keep the Hub look; the setup wizard always uses the
  Hub look.
- Every change is recorded in the audit log (name/color with before → after; logo changed or removed).

## 8. Architecture

| Area | Decision |
|---|---|
| Backend | Python, **Django** + **Django REST Framework** (API) |
| Frontend | Separate SPA: **React + TypeScript** (Vite), **Mantine** component library |
| Database | **PostgreSQL**; a single library per installation (the library is a singleton record) |
| Authentication | CPF + password; secure session cookies with CSRF protection; **2FA planned for later** |
| i18n | Django translations (backend, emails) + frontend i18n (pt-BR / en) |
| Email | The library's own SMTP server, set in Administração; Mailpit in development |
| Settings | Infrastructure in `.env`; everything else in the database, edited in the app (§3.2.5) |
| Runtime | **Docker Compose**: development compose, and a production compose (§8.2) |
| Tests | pytest (backend) and frontend tests, run by **GitHub Actions** on every pull request; load tests with **Locust** (§8.1) |
| Repository | Public on GitHub (`felipebvasco/biblioteca-standalone`), protected `main` |

### 8.1 Scalability targets ("large library")

Every feature is checked against a mass dataset and a load test before its pull request is opened (from roadmap
step 3 on: steps 1 and 2 come before the tooling, and step 3 load-tests everything carried over, step 2 included):

- **Dataset** (generated by `manage.py seed_mass`, removable): **50,000 members**, **200,000 copies** (about 60,000
  titles, books and magazines), **1,000,000 loans** in the history, 20,000 open loans and requests, 5,000 people in
  waiting lines, 30,000 fines, 1,000,000 audit events.
- **Load:** **200 concurrent users** (mostly members browsing and borrowing, some staff at the desk and in reports),
  run with Locust against the production setup.
- **Targets** (per endpoint, not only on average): p95 under **500 ms** for reads and under **1 s** for writes; no endpoint's p99 above 2 s, except
  report exports (under 10 s); error rate under 1%; no query whose count grows with the number of rows on a page
  (no N+1), checked by unit tests that assert query counts.
- Every list is paginated; searches and filters are backed by indexes (trigram indexes for name/title search).
- **Reference hardware:** the production compose limited to the smallest server of §8.3 (2 vCPU, 4 GB RAM via
  Docker resource limits), Locust running on the same machine outside those limits; each run records the machine
  and the limits used.
- Results of each run are recorded in the feature's docs file. The first measurement (step 3,
  [003](changes/003-scalability.md), on the stand-in `compose.loadtest.yaml`) did not meet every target at 200
  users on 2 vCPU: what was met at 100, 150 and 200 users is recorded there. Decision (2026-12-22, [007](changes/007-server-sizing.md)):
  - the 2 vCPU server is rated for **about 150** concurrent users. At 150 every target is met except Membros
    (p95 540 ms); at 100 all are met;
  - the 200-user target belongs to the **4 vCPU** size of §8.3;
  - **regression check on each pull request:** 150 users on the 2 vCPU limits must meet the targets, Membros' known
    exception aside, so a slowdown shows early. The 200-user run on 4 vCPU is done in roadmap step 6.

### 8.2 Self-hosted deployment

- `compose.prod.yaml`: PostgreSQL, the backend under gunicorn, the scheduler, and **Caddy** serving the built
  frontend and proxying the API, with **automatic HTTPS** (Let's Encrypt) for the domain in `.env`, or plain HTTP on
  a local network address. Security headers, secure cookies and the real client IP are set up by default.
- **Backups:** `scripts/backup.sh` (database dump + uploaded files into one dated archive, keeping the last N) and
  `scripts/restore.sh`; a daily backup job in the scheduler, off by default, turned on in `.env`.
- **Backups** go to a volume on the server; the guide recommends copying them off the server and shows how
  (e.g. `rsync`/`rclone`). The restore is tested end to end in CI-like conditions in roadmap step 6.
- **Upgrades:** releases are tagged (`vMAJOR.MINOR.PATCH`, changelog in `CHANGELOG.md`); pull the new tag,
  `docker compose -f compose.prod.yaml up -d --build`; migrations run on start, after an automatic backup.
  **Rollback:** check out the previous tag and restore that backup (documented and tested). Administração › Sistema
  shows the installed version (no automatic update check: no calls home).
- **Secret key rotation and moving servers:** documented; after a new secret key, sessions end and the SMTP
  password must be typed again.
- `docs/install.md`: step-by-step installation guide: the server for each library size (§8.3; minimum 2 vCPU,
  4 GB RAM), choosing a provider (a Brazilian datacenter; one that issues NFS-e when the library needs an invoice),
  DNS, `.env`, first run, setup wizard, email deliverability (SPF, DKIM and DMARC for the
  sender domain), backups (off-site copy), upgrades and rollback, changing the domain, logs
  (`docker compose logs`), recovery of the owner account.

### 8.3 Server sizing by library size

What to host the app on, by the **peak number of people using it at the same moment**, not the number of members.
As a **rough** guide, the peak is about 1–2% of the active members (those who borrowed in the last 12 months) in a
small library, and a smaller share in a big one: people's visits spread over the day. Opening times, and the catalog
shared on social media, raise it. The load test's users are much busier than real ones (each acts every ~3 s,
non-stop: about 50 times the busiest hour of the §8.1 dataset), so the limits below have room to spare.

| Size | Peak concurrent users | Example (rough) | Server | Basis |
|---|---|---|---|---|
| Small | up to 50 | school or community library, up to ~3,000 active members | 2 vCPU, 4 GB RAM, 40 GB SSD (or a mini PC or an old computer with 4 cores and 8 GB at the library) | Below the measured 2 vCPU point |
| Medium | up to 150 | municipal library, ~3,000–15,000 active members | 2 vCPU, 4 GB RAM, 80 GB SSD | **Measured** (step 3): all targets met at 100; at 150 all but Membros (p95 540 ms) |
| Large | up to 300 | large municipal or university library, ~15,000–50,000 active members (the §8.1 dataset) | 4 vCPU, 8 GB RAM, 160 GB SSD | **Estimated**, both the §8.1 target of 200 and the 300; not yet run on 4 vCPU. At 200 users, 2 vCPU were saturated (179% CPU), so 4 vCPU gives about twice the room, less PostgreSQL contention |
| Very large | more than 300 | library networks, state libraries | 8 vCPU, 16 GB RAM, or the database on its own server | **Estimated**: run the load test on the real server first |

- **CPU:** the measured runs used 2 whole physical cores of a desktop processor (AMD Ryzen 5 5500). A VPS "vCPU" is
  usually one thread of a shared core, often slower, so a 2 vCPU VPS may hold fewer people (around 100–150). Move to
  the next size when the peak gets close to the limit, not after.
- **Latency:** host close to the users, in a Brazilian datacenter. A server abroad adds about 120–200 ms to every
  request. The §8.1 targets are measured on the server itself and do not include network time.
- **Memory:** the measured 4 GB split was database 1.5 GB, API 2.25 GB and scheduler 256 MB. At the §8.1 dataset
  the database is about 1 GB, so with 8 GB its whole working set stays in memory. Gunicorn processes follow the
  cores (`2 × cores + 1` processes, 4 threads each), and PostgreSQL's memory settings follow the RAM. The
  production compose and `docs/install.md` (roadmap step 6) give the values for each size.
- **Disk:** the database (about 1 GB at the §8.1 dataset), covers (about 100 KB per title, so ~6 GB for 60,000
  titles), member photos and logos, and the local backups (14 kept by default, each about the size of the database
  plus the files). The sizes in the table leave room for growth and the system. Backups are also copied off the
  server (§8.2).
- Every size uses the same software. Changing size means moving to a bigger server or resizing the VPS, then
  restarting with the new values; no data migration is needed.
- The estimated rows are confirmed with the load test (`loadtest/README.md`) on the bigger limits before the install
  guide states them as measured.

## 9. Development workflow

- `main` is protected: changes arrive only through pull requests.
- One branch per task, named by type: `feat/...`, `fix/...`, `docs/...`, `chore/...`, `refactor/...`, `test/...`.
- Commit messages follow **[Conventional Commits](https://www.conventionalcommits.org/)**, e.g.:
  - `feat: add ISBN lookup with BrasilAPI fallback`
  - `fix: prevent renewal after due date`
  - `docs: update loan rules`
- Never commit secrets; configuration comes from environment variables (`.env`, not committed).
- **Every pull request** has a documentation file `docs/changes/NNN-*.md` (what was asked, what was done, how to
  test, unit tests, mass/load test results), unit tests, a load test run (§8.1, from step 3 on), and the verdict of a **neutral
  reviewer**: a fresh agent that reads only the documentation and checks that what was built fits this scope.
  The verdict goes in the docs file and the PR body.

## 10. Roadmap

Everything from the multi-tenant edition (its phases 1–3) is carried over. The self-hosted adaptation is done in
these pull requests, in order:

| # | Scope |
|---|---|
| 1 | Scope: this document, README, change docs and review process |
| 2 | Single library: remove the platform admin, the library list, joining/leaving and the library switcher; the library becomes a singleton; sign-up = membership; owners take over the legal documents; one card per member; audit visibility for owners/managers |
| 3 | Scalability: mass dataset (`seed_mass`), Locust scenarios, query-count tests and the fixes they show (§8.1) |
| 4 | Setup wizard and Administração (§3.2.4, §3.2.5): settings in the database, SMTP, integrations, staff moved here |
| 5 | Public catalog and sign-up modes (§3.2, §4.4); desk registration by staff (§4.1: minors approved in the same step, the "set your password" email, the documents accepted at first login); in desk-only mode no self-service membership (sign-up nor `POST /api/library/membership/`). The library's public data (`GET /api/library/`: name, look, contact), its logo and its tab icon stay public even with the public catalog off, because the login page and the browser tab show them |
| 6 | Self-hosted deployment: production compose with HTTPS, backups, upgrades and rollback, install guide (§8.2); the per-IP login limit sees the real client IP behind Caddy; the §8.1 load test repeated against `compose.prod.yaml` (step 3 used a stand-in, `compose.loadtest.yaml`) for each §8.3 size (at least 2 and 4 vCPU), with the gunicorn and PostgreSQL settings of each size |
| 7 | Import from spreadsheets (owners and managers): the collection (books by ISBN or full data, copies with registration numbers kept or assigned) and members (CSV, validated row by row with a preview and an error report; imported members accept the documents at first login and get a "set your password" email) |

**Out of scope** (study project): real online payments, SMS/WhatsApp, 2FA, branches (filiais), a lawyer's review of
the legal drafts.
