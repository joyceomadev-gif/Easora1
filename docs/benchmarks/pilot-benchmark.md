# Retail Core Pilot Benchmark Report

- **Date:** 2026-12-09
- **Benchmark Script:** `scripts/benchmark_pilot.py`
- **Target Tenant (`PLAN-RETAIL`):** `t_de10a08535b5` (`subdomain=pilot-retail`, container `tenant-t_de10a08535b5`, country `Nigeria / l10n_ng`, currency `NGN`)
- **Finance Tenant (`PLAN-FINANCE`):** `t_80dce5c984cb` (`subdomain=pilot-finance`, container `tenant-t_80dce5c984cb`, 11/11 ZGIL modules installed)

## Measurements

| Metric | Measured Value | Limit / Target |
|---|---|---|
| `PLAN-RETAIL` (`t_de10a08535b5`) RAM Usage (`docker stats --no-stream`) | `134MiB / 512MiB (26.17%)` | `< 512 MiB` |
| `PLAN-FINANCE` (`t_80dce5c984cb`) RAM Usage (`docker stats --no-stream`) | `138.4MiB / 1GiB (13.52%)` | `< 1024 MiB` |
| POS Checkout Latency (`sync_from_ui` storable item) | `488.6 ms` | `< 2000 ms` |
| POS Session Close Time (`action_pos_session_closing_control`) | `2120.9 ms` | `< 5000 ms` |
| Total Benchmark Cycle (`run_benchmark`) | `3030.7 ms` | — |

## Reproducing

```powershell
Get-Content scripts\benchmark_pilot.py -Raw | docker exec -i tenant-t_de10a08535b5 odoo shell -d t_de10a08535b5 --no-http --logfile=
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}" tenant-t_de10a08535b5 tenant-t_80dce5c984cb
```
