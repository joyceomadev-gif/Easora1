# Remote agent prompt — apply the review/final changes to the server

Copy the block below and give it to the remote agent that has shell access to the server.

---

## PROMPT (copy from here)

You are the deployment agent for the Easorar/ZGIL server. Apply the latest code from the GitHub repository to the running server. There are no active tenants on this server. Only the master Odoo runs. Do not create, delete or upgrade any tenant.

**Repository:** `https://github.com/joyceomadev-gif/Easora1.git`
**Branch to deploy:** `review/final`
**Required commits in history:** `4415813` (the Gate 2 fix), `07d3ed0`, `474ca4c` (template DB prefix rename), `bafa54f` (timeout fix, template builders, base module check, plan validation), and `b3e7c50` (PLAN-COMMERCE template fix and seed script network/volume discovery; latest commit on `review/final`). Verify all five, do not assume them.

### Rules

1. Work in the deploy directory — the folder that holds `docker-compose.yml` and `.env`. Find it first, for example with `docker inspect saas-master-odoo --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}'`. Call it `$DEPLOY_DIR`.
2. Never print, copy or commit `.env`, `DB_PASSWORD`, `AGENT_SECRET` or `ODOO_ADMIN_PASSWORD`. Use the values the `.env` file already has.
3. Take a database backup before you touch anything. Stop and report if the backup fails.
4. Do not run `git reset --hard`, `git clean -fd`, or `docker system prune`. Do not touch the `odoo-db-data`, `odoo-filestore` or `odoo-backups` volumes.
5. Report every command and its exit code. If any step fails, stop and report — do not improvise.

### Step 1 — Record the current state

```bash
cd "$DEPLOY_DIR"
git rev-parse HEAD > /tmp/deploy-before.sha
git status --short
docker ps --format '{{.Names}}\t{{.Status}}'
docker image inspect odoo-tenant:19.0 --format '{{.Id}}'
```

Save the old commit hash. It is your rollback point. Confirm that no container named `tenant-*` is running. If one is, stop and ask before you continue.

### Step 2 — Back up the master database

```bash
docker exec saas-master-db pg_dump -U odoo -Fc saas_master_db > /tmp/saas_master_db-$(date +%Y%m%d-%H%M).dump
ls -lh /tmp/saas_master_db-*.dump
```

The file must be non-empty. Keep it until the whole deploy is verified.

### Step 3 — Fetch the branch

```bash
cd "$DEPLOY_DIR"
git fetch origin
git checkout review/final
git pull --ff-only origin review/final
git rev-parse HEAD
git log --oneline -4
git merge-base --is-ancestor 4415813 HEAD && echo "HAS_4415813" || echo "MISSING_4415813"
git merge-base --is-ancestor 07d3ed0 HEAD && echo "HAS_07d3ed0" || echo "MISSING_07d3ed0"
git merge-base --is-ancestor 474ca4c HEAD && echo "HAS_474ca4c" || echo "MISSING_474ca4c"
git merge-base --is-ancestor bafa54f HEAD && echo "HAS_bafa54f" || echo "MISSING_bafa54f"
git merge-base --is-ancestor b3e7c50 HEAD && echo "HAS_b3e7c50" || echo "MISSING_b3e7c50"
```

The output must include `HAS_4415813`, `HAS_07d3ed0`, `HAS_474ca4c`, `HAS_bafa54f` and `HAS_b3e7c50`. If any is missing, the branch is older than this prompt. Stop and report.

### Step 3b — Rename template databases and filestores (prefix migration)

Commit `474ca4c` renamed the template prefix from `odoo_template_` to `easorar_template_`. The master DB plan rows and template rows are in a `noupdate="1"` data block, so `-u saas_master` will NOT update them. Do this step before Step 4.

1. Record the current names (read-only):
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname LIKE 'odoo_template_%' ORDER BY 1;"
   docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT id, db_name FROM saas_template; SELECT id, code, template_db FROM saas_plan ORDER BY id;"
   ```
   If no `odoo_template_%` DB exists and all rows already show `easorar_template_%`, skip points 2 to 4, but still run the `PLAN-COMMERCE` update in point 3 if that row is not already `easorar_template_base`.

2. Rename each old database (replace `<name>` with the part after `odoo_template_`):
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -c "ALTER DATABASE \"odoo_template_<name>\" WITH ALLOW_CONNECTIONS = true;"
   docker exec saas-master-db psql -U postgres -d postgres -c "ALTER DATABASE \"odoo_template_<name>\" RENAME TO \"easorar_template_<name>\";"
   ```

3. Update the master rows:
   ```bash
   docker exec saas-master-db psql -U postgres -d saas_master_db -c "UPDATE saas_plan SET template_db = replace(template_db, 'odoo_template_', 'easorar_template_') WHERE template_db LIKE 'odoo_template_%';"
   docker exec saas-master-db psql -U postgres -d saas_master_db -c "UPDATE saas_template SET db_name = replace(db_name, 'odoo_template_', 'easorar_template_') WHERE db_name LIKE 'odoo_template_%';"
   # PLAN-COMMERCE must use the lean base template, not finance. The bootstrap data block is noupdate, so -u will not change this row.
   docker exec saas-master-db psql -U postgres -d saas_master_db -c "UPDATE saas_plan SET template_db = 'easorar_template_base' WHERE code = 'PLAN-COMMERCE';"
   ```

4. Rename the filestore folders inside the `odoo-filestore` volume:
   ```bash
   docker compose run --rm --no-deps -T master-odoo sh -c 'cd /var/lib/odoo/filestore && for d in odoo_template_*; do [ -d "$d" ] || continue; n="easorar_template_${d#odoo_template_}"; [ -e "$n" ] && { echo "CONFLICT $n"; continue; }; mv "$d" "$n" && echo "RENAMED $d -> $n"; done; ls -d /var/lib/odoo/filestore/*template* 2>/dev/null'
   ```
   Every old folder must show `RENAMED`, and `CONFLICT` must not appear. Stop and report if it does.

5. Update `.env` (do not print it) and rebuild the agent:
   ```bash
   grep -n '^DEFAULT_TEMPLATE_DB=' .env
   sed -i 's|^DEFAULT_TEMPLATE_DB=odoo_template_|DEFAULT_TEMPLATE_DB=easorar_template_|' .env
   grep -n '^DEFAULT_TEMPLATE_DB=' .env
   docker compose build saas-agent
   docker compose up -d saas-agent
   docker inspect --format '{{.State.Health.Status}}' saas-agent
   ```
   `DEFAULT_TEMPLATE_DB` must now start with `easorar_template_`, and the agent must be `healthy`.

6. Confirm the rename and the plan rows:
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname LIKE '%template_%' ORDER BY 1;"
   docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT db_name FROM saas_template ORDER BY 1;"
   docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT code, template_db FROM saas_plan ORDER BY code;"
   ```
   No `odoo_template_` may remain. The plan rows must be: `PLAN-COMMERCE = easorar_template_base`, `PLAN-FINANCE = easorar_template_finance`, `PLAN-RETAIL = easorar_template_retail`, `PLAN-RETAIL-PLUS = easorar_template_retail`, `PLAN-SERVICES = easorar_template_service`, `PLAN-WAREHOUSE = easorar_template_warehouse`. Report all three lists.

### Step 4 — Update the master Odoo

The master container mounts `./addons/shared` and `./addons/third_party` from this folder, so the new code is already visible inside it. Restart it so the new Python loads, then update the `saas_master` module so the database matches the code.

```bash
cd "$DEPLOY_DIR"
docker compose stop master-odoo
docker compose run --rm --no-deps master-odoo odoo -d saas_master_db -u saas_master,zgil_theme --stop-after-init --no-http
echo "UPDATE_EXIT=$?"
docker compose up -d master-odoo
```

The `db` service stays on `postgres:16`. Do not recreate or replace `saas-master-db`, and do not run `docker compose up -d db`. The branch has no AI addons and no pgvector requirement. `zgil_theme` is in the `-u` list because the master DB has it installed and its data file migrates the old email button colour.

If `UPDATE_EXIT` is not `0`, restore the old commit (`git checkout $(cat /tmp/deploy-before.sha)`), run `docker compose up -d master-odoo`, and report the error.

### Step 5 — Rebuild the tenant image

The tenant image `odoo-tenant:19.0` copies the `zgil_*` addons into the image. Servers with no tenant still need the new image, or every future tenant starts on the old code.

```bash
cd "$DEPLOY_DIR"
docker compose build odoo-tenant
docker image inspect odoo-tenant:19.0 --format '{{.Id}}'
```

The image ID must differ from the one in Step 1. You do not start a tenant container. You do not clone or edit the contents of any template database (Step 3b only renames them).

### Step 5b — Check that all five template databases exist

The seed script now builds five templates: `easorar_template_base`, `easorar_template_retail`, `easorar_template_finance`, `easorar_template_service` and `easorar_template_warehouse`. Plans point to all five. Check which exist:

```bash
cd "$DEPLOY_DIR"
for db in easorar_template_base easorar_template_retail easorar_template_finance easorar_template_service easorar_template_warehouse; do
  docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 && echo "OK $db" || echo "MISSING $db"
done
```

If every line shows `OK`, skip this step. If any line shows `MISSING`, run the seeder from the deploy folder on the host. Without `--force`, it skips the templates that already exist and builds only the missing ones:

```bash
cd "$DEPLOY_DIR"
python3 scripts/seed_template_db.py --template all
echo "SEED_EXIT=$?"
```

Do NOT pass `--force`. Do NOT drop or overwrite an existing template database. If `SEED_EXIT` is not `0`, stop and report. Run the check loop again and confirm all five lines show `OK`. The script needs `python3` with the `docker` command available on the host. It uses the built `odoo-tenant:19.0` image, so it must run after Step 5.

### Step 6 — Verify

```bash
cd "$DEPLOY_DIR"
docker compose ps
docker inspect --format '{{.State.Health.Status}}' saas-master-odoo
docker logs --since 2m saas-master-odoo 2>&1 | grep -Ei 'error|critical|traceback' || echo "NO_ERRORS_IN_LOG"
docker exec saas-master-odoo curl -sL -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8069/web/login
docker exec saas-master-odoo grep -n '^import hmac' /opt/odoo/addons/shared/saas_master/models/saas_tenant.py
docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname LIKE 'easorar_template_%' ORDER BY 1;"
docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT code, template_db FROM saas_plan ORDER BY code;"
```

Expected: health `healthy`, HTTP `200`, log has no error lines, and the grep prints the `import hmac` line. That line is the important one — the missing import was the blocker that broke one-click SSO. The DB check must list all five `easorar_template_*` databases, and the plan rows must match the list in Step 3b point 6.

Do not create a test tenant to prove SSO. There are no tenants and this deploy must not create one.

### Step 7 — Report

Write a short report with:

1. `$DEPLOY_DIR` and the old commit hash.
2. The backup file name and size.
3. The new commit hash and `git log --oneline -3`.
3b. The template rename results: old and new DB names, filestore `RENAMED` lines, and the old and new `DEFAULT_TEMPLATE_DB` values.
3c. The plan rows (`code`, `template_db`) and the list of `easorar_template_*` databases. If Step 5b ran, report `SEED_EXIT` and which templates it built.
4. `UPDATE_EXIT` and the result of each verify check in Step 6.
5. The old and new `odoo-tenant:19.0` image IDs.
6. Anything that did not match the expected output, and what you did about it.

### Rollback (only if you need it)

```bash
cd "$DEPLOY_DIR"
docker compose stop master-odoo
git checkout $(cat /tmp/deploy-before.sha)
docker exec -i saas-master-db pg_restore -U odoo -d saas_master_db --clean --if-exists < /tmp/saas_master_db-YYYYMMDD-HHMM.dump
# If Step 3b ran, reverse the DB and filestore renames (easorar_template_* -> odoo_template_*)
# and restore DEFAULT_TEMPLATE_DB in .env, then rebuild saas-agent.
docker compose up -d --build master-odoo saas-agent
```

### Do not do these

- Do not merge the branch into `main`. A developer still has to review commit `0a799d4` — the reviewer wrote that fix, and the pilot must not ship code whose author and reviewer are the same person.
- Do not create or delete tenants.
- Do not run `seed_template_db.py` with `--force` or drop any template database.
- Do not change `BASE_DOMAIN`, Traefik rules, DNS or firewall settings.
- Do not print secrets.

## PROMPT (end)
