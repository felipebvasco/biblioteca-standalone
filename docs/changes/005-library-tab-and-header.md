# 005 — The library's name and icon in the header and the browser tab

Requirements §7.4 (Identidade visual), outside the roadmap steps: asked by the owner after trying the demo.

## Asked

"Make the parts in this image configurable from library to library, so each person who hosts the app can make a
site with its own look." The images showed the header ("Hub dos Livros" with the book) and the browser tab
(icon and the title "Hub dos Livros"). The owner's choices:

- **Tab icon:** the library's logo, used automatically. Without a logo, its initials on its color; with neither,
  the Hub's book.
- **Tab title:** "Page · Library" (e.g. "Acervo · Biblioteca Central").
- **Header:** always the library, not only once it has a logo or color.
- **Credit:** "Hub dos Livros" stays at the bottom of every page, always shown.

## Done

### Backend

- **`GET /api/library/favicon.png?v=<logo version>&size=32|180`**: public (like the logo, since the tab loads it
  before any login). It shows the logo on a white rounded square, the same tile as in the header, because logos
  may be dark or transparent and tab bars are light or dark.
  - The icon is drawn from the stored logo (at most 512 px, about 17 ms of CPU) **once per logo version and
    size**, then kept in the shared cache. A new logo means a new version, so a new icon.
  - The current version is cached by browsers for a year (`immutable`). An old or made-up `v` gets a redirect
    (302, `no-cache`) to the current URL, so random URLs cannot make the server draw icons.
  - Any other size falls back to 32. Without a logo the endpoint answers 404.
  - It is **outside the consent gate** (§2.1.1), like the logo: the consent screen and the tab show it to someone
    logged in who has not accepted new documents yet.
  - Privacy: the icon is made from the logo, which is already public by a versioned URL, with its metadata
    stripped. It carries no personal data, and its 404 without a logo reveals only what `GET /api/library/`
    already shows.
- The library's `branding` (in `GET /api/library/` and the Identidade visual screen) gains `favicon_url`, null
  without a logo.

### Frontend

- **Browser tab** (`DocumentHead`, mounted once for the whole app):
  - the title is the page's menu name plus the library's display name;
  - the icon is the logo (with a 180 px `apple-touch-icon` for phones); without a logo, an SVG of the initials on
    the library's color, drawn in the browser with no request; with neither, the Hub's book;
  - before the library is known (loading, or not set up yet), "Hub dos Livros" and the book, as in `index.html`.
- **Header:** always the library's name with its logo, or its initials. Before, it showed this only once a logo or
  color had been set; until then it showed "Hub dos Livros".
- **Login and sign-up card:** the library's logo or initials in place of the Hub's book.
- **Footer:** "Hub dos Livros" is always shown as the software's name, next to the legal links, on every page
  (the public ones included).

### Emails

- Emails sent for the library are now **always headed by its display name**, as the app header is. Its logo and
  color are used when set. Without them, the Hub's dark header and terracotta button stay. Before, a library with
  neither got a "Hub dos Livros" header. The software's line stays in the footer.
- **Nothing new to configure:** the owner or manager sets the display name, logo and color in Configurações ›
  Identidade visual, as before. The tab and the header now follow them too.

### Docs

In [requirements](../requirements.md):

- §7.4 "Where it applies": the header, the login and sign-up cards, the browser tab (title, icon, edge cases),
  emails, and the credit;
- §2.1.1: the consent gate lets the logo and the tab icon through;
- §3.2.2: emails always carry the library's name;
- §3.3.1: "Hub dos Livros" is the default look and the credit; the branding line lists the new places;
- §10, step 5: the logo and the tab icon stay public with the public catalog off.

Also the [README](../../README.md) features line, and the change index (numbering by pull request).

### Deliberately left out

- A separate favicon upload: the owner chose to use the logo.
- Hiding the "Hub dos Livros" credit: the owner chose to keep it always visible.
- Book titles in the tab of a book's page: these pages use the menu name ("Acervo · …").
- The email footer line "Hub dos Livros: suas bibliotecas em um só lugar" comes from the multi-library edition.
  It does not fit a single library, and it will be reworded separately (done in
  [006](006-test-log-round-1.md): "Enviado pelo Hub dos Livros, o sistema da biblioteca").

## How to test

1. Log in as an owner or manager (in the demo: Olívia or Marcos) and open Configurações › Identidade visual.
2. **Default state** (no logo, no color; display name blank = the registered name, or set):
   - the header and the login and sign-up cards show the name and its initials;
   - the tab says e.g. "Painel · Biblioteca Central", or "Entrar · Biblioteca Central" on the login page;
   - the tab icon is the Hub's book;
   - the footer says "Hub dos Livros" on every page, the public ones included.
3. Change the display name: the header and the tab title follow.
4. Pick a color: the tab icon becomes the initials, white on that color. **Voltar ao padrão do Hub** (with no
   logo) brings the book back.
5. Upload a logo: the header, the login card and the tab icon show it. Check it on a dark browser theme too (the
   white tile keeps it visible). On a phone, "add to home screen" uses the 180 px icon.
6. Remove the logo: back to the initials (or the book, with no color).
7. Log in as Igor (who has not accepted the Terms): the consent screen shows the library's logo in the tab.
8. With no library yet, or while it loads, the tab says "Hub dos Livros" with the book.
9. Open the icon URL directly (from `favicon_url`):
   - the current version answers with `Cache-Control: … immutable`;
   - `v=0` redirects to the current one;
   - `size=999` gives 32 px;
   - with no logo it answers 404.
10. Mailpit (http://localhost:8025): an email from a library with no logo nor color is headed by its name.

## Unit tests

- Backend:
  - the favicon is generated from the logo at both sizes (any other size falls back to 32);
  - its center has the logo's color and its corners are transparent (rounded tile);
  - it is cached long only for the current version; an old version redirects; it answers 404 without a logo;
  - it is drawn once per logo version (and again after a new logo);
  - it loads for someone logged in who has not accepted the documents (the consent gate blocks the rest);
  - emails from a library with no color nor logo are headed by its name, with the credit in the footer.
  - Suite: **447 passed** (after rebasing on PR #4).
- Frontend:
  - the tab title per page, with the library's name;
  - the header shows the library with no logo or color, and the credit is shown;
  - the logo used as the tab icon and the phone icon;
  - the route names, and the initials icon drawn on the library's color.
  - Suite: **160 passed**; typecheck, lint and build clean.

## Mass and load tests

One new public endpoint, requested once per browser and logo version: the immutable cache keeps it out of normal
traffic, so the §8.1 load test is unchanged. Drawing the 180 px icon takes about 17 ms of CPU, from the stored
512 px logo, once per logo version thanks to the server cache.

## Neutral review

**APPROVED WITH CHANGES.** The change fits §1 and §7.4, and the owner's four decisions are reflected in §7.4.
16 findings, all addressed:

| # | Finding | Done |
|---|---|---|
| 1, 2 | §3.3.1 still presented "Hub dos Livros" as the app's identity | Reworded as the default look and the credit; branding line lists header, cards, tab, emails |
| 3 | §3.2.2: emails kept the old "only when set" rule | Emails now always carry the library's name (code, test and §3.2.2) |
| 4 | The consent gate would block the tab icon | **Real bug, fixed**: the icon is exempt like the logo; behavioural test; §2.1.1 |
| 5 | Step 5 (catalog off) must keep the logo and icon public | §10 step 5 row |
| 6 | Any `v` drew a new icon: CPU cost from random URLs | Server cache per logo version and size; old or made-up `v` redirects; tests |
| 7 | Privacy reasoning not on record | Sentence under Backend |
| 8 | Contrast of the initials not stated | §7.4: same contrast-checked shade and text as buttons |
| 9 | Tab title for pages with no menu name, and language | §7.4: form names (login, sign-up…), display name alone otherwise, interface language |
| 10 | §7.4 named only the login card | "login and sign-up cards" |
| 11 | Numbering gap 003 → 005 | Row 004 (PR #4, open) and numbering by pull request in the index |
| 12 | "How to test" missing cases | Rewritten: default state, name change, color reset, dark theme, consent, loading, direct URL, email |
| 13 | Docs list incomplete | All sections listed |
| 14 | "Last updated" date | 2026-12-22 |
| 15 | README features line | Header and browser tab added |
| 16 | Review still pending | This section, also in the pull request |
