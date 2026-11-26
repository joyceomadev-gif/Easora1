import urllib.request
import urllib.parse
import re
import http.cookiejar
from passlib.hash import pbkdf2_sha512
import psycopg2

print("--- Step 4: Database Hash Verification in Tenant DB ---")
conn = psycopg2.connect(host="db", port=5432, user="postgres", password="odoo", dbname="tenant_zenith")
cur = conn.cursor()
cur.execute("SELECT id, login, password FROM res_users WHERE id = 2;")
uid, login, pw_hash = cur.fetchone()
print(f"Tenant User: id={uid}, login={login}")
print(f"Stored Hash prefix: {pw_hash[:45]}...")
is_valid = pbkdf2_sha512.verify("StrongPassword123!", pw_hash)
print(f"Password Verification against 'StrongPassword123!': {is_valid}")
assert is_valid, "CRITICAL: Password hash verification failed!"

print("\n--- Step 5: Real HTTP Login on Tenant ---")
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# Fetch login page
req = urllib.request.Request("http://saas-traefik/web/login", headers={"Host": "zenith.localhost"})
res = opener.open(req)
html = res.read().decode("utf-8")
csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', html).group(1)

# Submit login
post_data = urllib.parse.urlencode({
    "csrf_token": csrf,
    "login": "owner@zenith.com",
    "password": "StrongPassword123!",
}).encode("utf-8")

login_req = urllib.request.Request("http://saas-traefik/web/login", data=post_data, headers={"Host": "zenith.localhost"})
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

no_redir_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj), NoRedirect)
try:
    login_res = no_redir_opener.open(login_req)
    code = login_res.status
    loc = login_res.headers.get("Location")
except urllib.error.HTTPError as e:
    code = e.code
    loc = e.headers.get("Location")

print(f"HTTP Login Status: {code}, Location: {loc}")
assert code in (302, 303), f"Login failed, expected redirect, got {code}"
print("[SUCCESS] Customer logged into tenant instance with chosen password!")

print("\n--- Step 6: Master Portal User Check ---")
mconn = psycopg2.connect(host="db", port=5432, user="postgres", password="odoo", dbname="saas_master_db")
mcur = mconn.cursor()
mcur.execute("SELECT id, login FROM res_users WHERE login = %s;", ('owner@zenith.com',))
row = mcur.fetchone()
print(f"Master Portal User: {row}")
assert row, "Portal user was not created on master database!"
print("[SUCCESS] Master portal user exists and is linked!")

print("\n============================================================")
print("ALL LIVE ACCEPTANCE CHECKS PASSED: PASSWORD LOGS IN PERFECTLY!")
print("============================================================")
