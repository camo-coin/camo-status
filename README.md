# Seals reports (outside checks)

Written by the "Seals (Harbor, Vault)" workflow on `main`. Report only.

| File | Seal | How often | Checks |
| --- | --- | --- | --- |
| `harbor.json` | Seal Harbor | hourly | camocoin.org points at GitHub Pages, HTTPS certificate, main pages load, seed nodes reachable |
| `vault.json` | Seal Vault | daily | release key on the site, download links, signed release files match |

`status`: `OK`, `WARN` or `CRIT`; `problems` lists what needs a look. Seal Command reads these together with the
seed feeds (`seed1.json`, `seed2.json` on `main`).
