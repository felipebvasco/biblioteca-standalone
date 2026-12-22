# 007 — Server sizing by library size

Requirements §8.1 and §8.3, outside the roadmap. Docs only.

## Asked

The owner asked three things:

1. How much each server option would cost on a VPS.
2. How many concurrent users their own computer could hold.
3. To record the computer recommendation for each library size.

This also settles the decision left open in [003](003-scalability.md). There, the step 3 load test on 2 vCPU met
every target at 100 concurrent users and all but one (Membros) at 150, but not at 200.

## Done

- **[requirements §8.3](../requirements.md) (new): server sizing by library size.** Four sizes (small, medium,
  large, very large), each with:
  - the peak concurrent users, with a rough guide from members to peak (about 1–2% of active members in a small
    library, less in a big one);
  - an example of the library type;
  - the server (vCPU, RAM, disk);
  - whether the number is **measured** or **estimated**.

  The section also states that the step 3 runs used 2 whole physical cores, while a VPS vCPU is usually one
  thread of a shared core. So a 2 vCPU VPS may hold fewer people (about 100–150), and a library should move up a
  size before reaching the limit.
- §8.3 also covers:
  - latency: host in Brazil, and the targets do not include network time;
  - the measured memory split;
  - where the disk sizes come from.
- **§8.1:** the decision is recorded:
  - 2 vCPU is rated for about 150 concurrent users (Membros p95 540 ms at 150);
  - the 200-user target is the 4 vCPU size;
  - the regression check on each pull request is 150 users on 2 vCPU;
  - the "minimum server" now points to §8.3.
- **§8.2:** the install guide points to §8.3, and covers choosing a provider (Brazilian datacenter, invoice).
- **§10, step 6:** the load test runs for each size (at least 2 and 4 vCPU), with per-size settings.
- **[003](003-scalability.md)** has a "Decided in 007" note.
- **README:** the capacity line matches §8.1 and links §8.3.

### Prices (reference only, checked on 2026-12-22)

Prices change often and promotions end. They are not in the requirements. Each line gives the monthly price of
the size and its source:

| Provider | Datacenter | Medium: 2 vCPU, 4 GB | Large: 4 vCPU, 8 GB or more | Notes |
|---|---|---|---|---|
| Hostinger | São Paulo | ~R$ 30–39 (promotional, long term)* | KVM 4 (4 vCPU, 16 GB): ~R$ 50 promotional*, renewing at US$ 28.99 (official page in dollars) | No Brazilian invoice (NFS-e), per a third-party comparison* |
| Locaweb / KingHost | Brazil | ~R$ 33–38 (promotional, 4 GB)* | not found | Issue NFS-e (useful for a CNPJ), per a third-party comparison* |
| Hetzner | Europe, USA | CX23: €5.49 + €0.50 IPv4 (~R$ 36) | CX33: €8.49 + €0.50 (~R$ 58) | Cheapest, but ~150–200 ms away from Brazil, and the line had limited availability in 2026 |
| DigitalOcean | USA (and others) | US$ 24 (~R$ 130–150) | US$ 48 (~R$ 260–300) | Shared vCPUs |

\* Not verified on the provider's official page: taken from third-party comparisons (linked below). Hetzner's CX23
and CX33 prices are from Hetzner's official price adjustment page; DigitalOcean's are from its official pricing
page. Conversions in reais are approximate. Check the official page, and the **renewal** price, before hiring. For a
library in Brazil, a São Paulo datacenter keeps the app responsive. A municipal library that needs an invoice should
pick a provider that issues NFS-e.

Sources:
- [Hetzner price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)
- [Hetzner 2026 availability](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/)
- [VPS no Brasil, comparativo 2026](https://hackceleration.com/pt/labs/brasileiro/vps-brasil) (Hostinger and
  Locaweb/KingHost prices, NFS-e)
- [Locaweb VPS](https://www.locaweb.com.br/vps-locaweb) (official page)
- [Quanto custa uma VPS (2026)](https://horadecodar.com.br/valor-vps/)
- [Hostinger VPS](https://www.hostinger.com/vps-hosting)
- [Hostinger VPS renewal prices](https://valebyte.com/es/alternatives/hostinger/)
- [DigitalOcean Droplet pricing](https://www.digitalocean.com/pricing/droplets)

### The owner's computer (estimate, not measured)

The computer has an AMD Ryzen 5 5500 (6 cores, 12 threads with SMT) and 16 GB RAM. That is three times the
physical cores the step 3 runs used. Adding cores does not scale linearly: PostgreSQL shares the machine, and SMT
threads add much less than whole cores. With Gunicorn set to the cores (13 processes), the estimate is about
**300–400 concurrent users**, if the computer is not busy with other work.

A desktop used as a server also needs:
- to stay on all the time, with a no-break;
- to be reachable: a fixed address, or a tunnel when the internet provider blocks ports 80/443 or uses CGNAT;
- the off-site backups of §8.2;
- care with LGPD: members' personal data would live on a personal computer, so it needs disk encryption, its own
  user account and limited physical access.

A load test on the full machine would turn this estimate into a measurement (`loadtest/README.md`, about 40
minutes, with the mass data loaded).

## How to test

Docs only. Read §8.1 and §8.3 together: the measured row (medium, 150) matches [003](003-scalability.md). The
large and very large rows say they are estimates.

## Unit tests

None (docs only). The suites are unchanged.

## Mass and load tests

No new run (docs-only exception to §9). §8.3 reuses the step 3 runs. The estimated rows will be measured when the production compose (roadmap
step 6) gives the values per size.

## Neutral review

**APPROVED WITH CHANGES.** In scope, prices kept out of the requirements, index correct. 14 findings, all addressed:

| # | Finding | Done |
|---|---|---|
| 1 | "Measured at 150" hid the Membros miss (p95 540 ms) | §8.1, §8.3 and the README state it |
| 2 | 1–2% of 50,000 members would be the "very large" size | The share drops with size; member ranges per size; "active member" defined; the load test's busy users noted |
| 3 | The Large row's 200 read as measured | Both 200 and 300 marked estimated, with the reasoning (179% CPU at 200 on 2 vCPU) |
| 4 | §8.1 pointed to §8.2 for the minimum server; the regression pass rule was undefined | Points to §8.3; regression check = 150 users on 2 vCPU; 200 on 4 vCPU in step 6 |
| 5 | 003 still showed the decision as open | "Decided in 007" note |
| 6 | Step 6 did not plan the per-size runs | §10 step 6 updated |
| 7 | Latency only in 007 | §8.3 latency bullet |
| 8 | PostgreSQL RAM had no basis | Measured memory split and database size |
| 9 | Disk sizes had no basis | Database, covers, photos and backups estimate |
| 10 | Invoices not in the install guide | Provider choice added to §8.2 |
| 11 | Unsourced or third-party prices | Marked; official links added where they exist |
| 12 | 15 vs 16 GB; 450 was linear; SMT; CGNAT; LGPD | 16 GB; estimate 300–400; SMT, CGNAT and LGPD notes |
| 13 | §9 asks for a load test | Docs-only exception stated |
| 14 | README link to §8.3 | Added |
