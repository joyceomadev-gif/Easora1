# Remote agent prompt — apply the review/final changes to the server

Copy the block below and give it to the remote agent that has shell access to the server.

---

## PROMPT (copy from here)

You are the deployment agent for the Easorar/ZGIL server. Apply the latest code from the GitHub repository to the running server. There are no active tenants on this server. Only the master Odoo runs. Do not create, delete or upgrade any tenant.

**Repository:** `https://github.com/joyceomadev-gif/Easora1.git`
**Branch to deploy:** `review/final`
**Required commit in history:** `4415813` (the Gate 2 fix), `07d3ed0` and `474ca4c` (template DB prefix rename; the latest code commit on `review/final`; verify all three, do not assume them)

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
```

The output must include `HAS_4415813`, `HAS_07d3ed0` and `HAS_474ca4c`. If any is missing, the branch is older than this prompt. Stop and report.

### Step 3b — Rename template databases and filestores (prefix migration)

Commit `474ca4c` renamed the template prefix from `odoo_template_` to `easorar_template_`. The master DB plan rows and template rows are in a `noupdate="1"` data block, so `-u saas_master` will NOT update them. Do this step before Step 4.

1. Record the current names (read-only):
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname LIKE 'odoo_template_%' ORDER BY 1;"
   docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT id, db_name FROM saas_template; SELECT id, code, template_db FROM saas_plan ORDER BY id;"
   ```
   If no `odoo_template_%` DB exists and all rows already show `easorar_template_%`, skip to point 5.

2. Rename each old database (replace `<name>` with the part after `odoo_template_`):
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -c "ALTER DATABASE \"odoo_template_<name>\" WITH ALLOW_CONNECTIONS = true;"
   docker exec saas-master-db psql -U postgres -d postgres -c "ALTER DATABASE \"odoo_template_<name>\" RENAME TO \"easorar_template_<name>\";"
   ```

3. Update the master rows:
   ```bash
   docker exec saas-master-db psql -U postgres -d saas_master_db -c "UPDATE saas_plan SET template_db = replace(template_db, 'odoo_template_', 'easorar_template_') WHERE template_db LIKE 'odoo_template_%';"
   docker exec saas-master-db psql -U postgres -d saas_master_db -c "UPDATE saas_template SET db_name = replace(db_name, 'odoo_template_', 'easorar_template_') WHERE db_name LIKE 'odoo_template_%';"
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

6. Confirm the rename:
   ```bash
   docker exec saas-master-db psql -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname LIKE '%template_%' ORDER BY 1;"
   docker exec saas-master-db psql -U postgres -d saas_master_db -tAc "SELECT id, db_name FROM saas_template;"
   ```
   No `odoo_template_` may remain. Report both lists.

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

### Step 6 — Verify

```bash
cd "$DEPLOY_DIR"
docker compose ps
docker inspect --format '{{.State.Health.Status}}' saas-master-odoo
docker logs --since 2m saas-master-odoo 2>&1 | grep -Ei 'error|critical|traceback' || echo "NO_ERRORS_IN_LOG"
docker exec saas-master-odoo curl -sL -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8069/web/login
docker exec saas-master-odoo grep -n '^import hmac' /opt/odoo/addons/shared/saas_master/models/saas_tenant.py
```

Expected: health `healthy`, HTTP `200`, log has no error lines, and the grep prints the `import hmac` line. That line is the important one — the missing import was the blocker that broke one-click SSO.

Do not create a test tenant to prove SSO. There are no tenants and this deploy must not create one.

### Step 7 — Report

Write a short report with:

1. `$DEPLOY_DIR` and the old commit hash.
2. The backup file name and size.
3. The new commit hash and `git log --oneline -3`.
3b. The template rename results: old and new DB names, filestore `RENAMED` lines, and the old and new `DEFAULT_TEMPLATE_DB` values.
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
- Do not change `BASE_DOMAIN`, Traefik rules, DNS or firewall settings.
- Do not print secrets.

## PROMPT (end)
