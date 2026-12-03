"""HTTPS transport and Garden owner management, using synthetic data only."""
import json
import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from dashboard.app import app
from dashboard.mcp_manager import MCPStore, HTTPSConnector
from dashboard.mcp_routes import _RATE
from dashboard.mcp_oauth import CALLBACK, SCOPE, pkce_challenge
from dashboard.rbac import initialize_rbac_schema
from dashboard.users import hash_password, initialize_dashboard_users
from utils.ai_kb import initialize_ai_kb_schema
from utils.discord_metadata import initialize_discord_metadata_schema
from utils.privacy import redact_sensitive_text
from utils.settings import initialize_settings_from_env

GUILD = "999999999999999999"
URL = "https://garden.example.test"
HEADERS = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-11-25"}


class GardenMCPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.database = self.root / "data.db"
        self.env = patch.dict(os.environ, {
            "DATABASE_PATH": str(self.database), "MESSAGE_CONTEXT_DB_PATH": str(self.root/"message_context.db"),
            "STAFF_CONTEXT_DB_PATH": str(self.root/"staff_context.db"), "BANK_DATABASE_PATH": str(self.root/"brobank.db"),
            "DASHBOARD_ENABLED": "true", "DASHBOARD_AUTH_MODE": "password",
            "DASHBOARD_USERNAME": "owner", "DASHBOARD_PASSWORD": "test-password",
            "DASHBOARD_PUBLIC_URL": URL, "DASHBOARD_COOKIE_SECURE": "false",
            "GUILD_ID": GUILD, "MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS": "12",
            "EXCLUDED_VOICE_CHANNEL_IDS": "", "VC_EXCLUDED_USER_IDS": "",
        })
        self.env.start()
        initialize_settings_from_env()
        initialize_dashboard_users()
        initialize_rbac_schema()
        initialize_discord_metadata_schema()
        initialize_ai_kb_schema()
        with closing(sqlite3.connect(self.database)) as db, db:
            self.owner_id = db.execute("SELECT id FROM dashboard_users WHERE username='owner'").fetchone()[0]
            db.execute("INSERT INTO dashboard_users(username,password_hash,role,status,auth_provider,access_source) VALUES(?,?,'admin','active','password','legacy')",
                       ("other", hash_password("other-password")))
            db.executemany("INSERT INTO dashboard_discord_channels(id,guild_id,name,type,position,parent_name,nsfw,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                [(str(i), GUILD, label, kind, i, "Fixture", 0, "2026-01-01") for i,label,kind in
                 [(10,"general","text"), (11,"staff","text"), (12,"excluded","text"), (30,"voice","voice")]])
            db.execute("INSERT INTO dashboard_discord_channels(id,guild_id,name,type,updated_at) VALUES('40','123','foreign','text','2026-01-01')")
            db.execute("INSERT INTO ai_kb_sources(id,created_at,updated_at,source_name,source_type,source_visibility,ai_enabled,raw_content) VALUES(1,'today','today','Public guide','faq','public',1,'public guide'),(2,'today','today','Private guide','faq','staff',1,'private guide')")
            db.execute("INSERT INTO ai_kb_chunks(source_id,created_at,updated_at,source_name,source_type,source_visibility,ai_enabled,content) VALUES(1,'today','today','Public guide','faq','public',1,'test public answer'),(2,'today','today','Private guide','faq','staff',1,'test private answer')")
        for name in ("message_context.db", "staff_context.db", "brobank.db"):
            with closing(sqlite3.connect(self.root/name)):
                pass
        with closing(sqlite3.connect(self.root/'message_context.db')) as db, db:
            db.execute('''CREATE TABLE message_context_messages(id INTEGER PRIMARY KEY,guild_id INTEGER,channel_id INTEGER,parent_channel_id INTEGER,channel_name TEXT,message_id INTEGER,author_id INTEGER,author_name TEXT,timestamp TEXT,content TEXT,source TEXT,is_deleted INTEGER,is_bot INTEGER,is_webhook INTEGER)''')
            now = datetime.now(timezone.utc).isoformat()
            rows = [(GUILD,10,'test approved'),(GUILD,11,'test private'),(GUILD,12,'test excluded'),('123',10,'test other guild')]
            db.executemany("INSERT INTO message_context_messages VALUES(?,?,?,NULL,'fixture',?,8,'Fixture',?,?,'live_discord',0,0,0)", [(i,guild,channel,i+100,now,content) for i,(guild,channel,content) in enumerate(rows,1)])
        _RATE.clear()
        self.client = TestClient(app, base_url=URL)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.tmp.cleanup()

    def csrf(self, response):
        return re.search('name="csrf" value="([^"]+)"', response.text).group(1)

    def login(self, username="owner", password="test-password"):
        page = self.client.get("/login")
        response = self.client.post("/login", data={"username": username, "password": password, "csrf": self.csrf(page)}, follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text[:200])

    def page(self):
        response = self.client.get("/settings/mcp")
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response

    def scope_form(self, **overrides):
        page = self.page()
        revision = re.search('name="revision" value="([^"]+)"', page.text).group(1)
        data = {"csrf": self.csrf(page), "revision": revision, "enabled": "yes", "confirm": "yes",
                "channel_ids": "10,12", "staff_channel_ids": "", "voice_channel_ids": "30",
                "knowledge_source_ids": "1", "enabled_tools": ["get_health", "list_channels", "search_messages", "search_knowledge"]}
        data.update(overrides)
        return data

    def save_scope(self, **overrides):
        response = self.client.post("/settings/mcp/scope", data=self.scope_form(**overrides), follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text[:300])

    def create_token(self):
        page = self.page()
        response = self.client.post("/settings/mcp/tokens", data={"csrf": self.csrf(page), "days": "90", "label": "Test Mac"})
        self.assertEqual(response.status_code, 200, response.text[:200])
        token = re.search(r'id="mcp-new-token"[^>]*value="(bedmcp_[A-Za-z0-9_-]{43})"', response.text).group(1)
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertNotIn(token, self.page().text)
        return token

    def rpc(self, token, method, params=None, rid=1, **headers):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if rid is not None:
            body["id"] = rid
        return self.client.post("/mcp", json=body, headers={**HEADERS, "Authorization": f"Bearer {token}", **headers})

    def oauth_client(self):
        page = self.page()
        response = self.client.post('/settings/mcp/oauth/client', data={'csrf': self.csrf(page), 'confirm':'yes'})
        self.assertEqual(response.status_code, 200, response.text[:200])
        client_id = re.search(r'id="mcp-new-client-id"[^>]*value="([^"]+)"', response.text).group(1)
        secret = re.search(r'id="mcp-new-client-secret"[^>]*value="([^"]+)"', response.text).group(1)
        self.assertNotIn(secret, self.page().text)
        return client_id, secret

    def authorization_params(self, client_id, **changes):
        params = {'client_id':client_id, 'response_type':'code', 'redirect_uri':CALLBACK,
                  'code_challenge_method':'S256', 'code_challenge':pkce_challenge('a'*43),
                  'state':'fixture-oauth-state', 'scope':SCOPE, 'resource':URL+'/mcp'}
        params.update(changes)
        return params

    def approve(self, params, logged_in=True, decision='approve'):
        response = self.client.get('/mcp/oauth/authorize', params=params, follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text)
        if not logged_in:
            self.assertEqual(urlsplit(response.headers['location']).path, '/login')
            page = self.client.get('/login')
            self.assertIn('requested ChatGPT MCP connection', page.text)
            login = self.client.post('/login', data={'username':'owner','password':'test-password','csrf':self.csrf(page)}, follow_redirects=False)
            self.assertEqual(urlsplit(login.headers['location']).path, '/mcp/oauth/consent')
        page = self.client.get('/mcp/oauth/consent')
        self.assertEqual(page.status_code, 200, page.text[:200])
        nonce = re.search('name="nonce" value="([^"]+)"', page.text).group(1)
        response = self.client.post('/mcp/oauth/consent', data={'csrf':self.csrf(page),'nonce':nonce,'decision':decision,'reviewed':'yes'}, follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text)
        target = urlsplit(response.headers['location'])
        self.assertEqual(f'{target.scheme}://{target.netloc}{target.path}', CALLBACK)
        query = parse_qs(target.query)
        self.assertEqual(query['iss'], [URL])
        self.assertEqual(query['state'], [params['state']])
        return query

    def exchange(self, client_id, secret, code, **changes):
        data = {'grant_type':'authorization_code', 'code':code, 'redirect_uri':CALLBACK,
                'resource':URL+'/mcp','code_verifier':'a'*43}
        data.update(changes)
        return self.client.post('/mcp/oauth/token', data=data, auth=(client_id,secret))

    def test_oauth_login_consent_and_refresh(self):
        self.login()
        self.save_scope()
        client_id, secret = self.oauth_client()
        public = self.client.get('/.well-known/oauth-protected-resource/mcp').json()
        self.assertEqual(public['resource'], URL+'/mcp')
        server = self.client.get('/.well-known/oauth-authorization-server').json()
        self.assertEqual(server['issuer'], URL)
        self.assertTrue(server['authorization_response_iss_parameter_supported'])
        self.assertEqual(server['code_challenge_methods_supported'], ['S256'])
        reply = self.client.post('/mcp', json={}, headers=HEADERS)
        self.assertEqual(reply.status_code, 401)
        self.assertIn('resource_metadata=', reply.headers['www-authenticate'])
        self.client.cookies.clear()
        code = self.approve(self.authorization_params(client_id), logged_in=False)['code'][0]
        self.assertEqual(self.exchange(client_id, secret, code, code_verifier='b'*43).status_code, 400)
        self.assertEqual(self.exchange(client_id, secret, code, resource='https://other.test/mcp').status_code, 400)
        self.assertEqual(self.exchange(client_id, 'bedsecret_'+'a'*43, code).status_code, 401)
        result = self.exchange(client_id, secret, code)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn('no-store', result.headers['cache-control'])
        access, refresh = result.json()['access_token'], result.json()['refresh_token']
        self.assertEqual(self.rpc(access,'initialize',{'protocolVersion':'2025-11-25'}).status_code, 200)
        tools = self.rpc(access,'tools/list').json()['result']['tools']
        self.assertEqual(tools[0]['_meta']['securitySchemes'], [{'type':'oauth2','scopes':[SCOPE]}])
        messages = self.rpc(access, 'tools/call', {'name':'search_messages','arguments':{'query':'test'}})
        self.assertEqual([row['excerpt'] for row in json.loads(messages.json()['result']['content'][0]['text'])['data']['rows']], ['test approved'])
        data = {'grant_type':'refresh_token','refresh_token':refresh,'client_id':client_id,'client_secret':secret,'resource':URL+'/mcp'}
        rotated = self.client.post('/mcp/oauth/token', data=data)
        self.assertEqual(rotated.status_code, 200, rotated.text)
        self.assertEqual(self.rpc(access,'tools/list').status_code, 401)
        next_access = rotated.json()['access_token']
        self.assertEqual(self.rpc(next_access,'tools/list').status_code, 200)
        self.assertEqual(self.client.post('/mcp/oauth/token', data=data).status_code, 400)
        self.assertEqual(self.rpc(next_access,'tools/list').status_code, 401)
        with closing(sqlite3.connect(self.database)) as db:
            output = ''.join(str(db.execute(f'SELECT * FROM {table}').fetchall()) for table in ('dashboard_mcp_oauth_clients','dashboard_mcp_oauth_codes','dashboard_mcp_oauth_sessions','dashboard_mcp_oauth_used_refresh','dashboard_mcp_tokens','dashboard_mcp_audit'))
            for credential in (secret,code,access,refresh,next_access):
                self.assertNotIn(credential, output)
                self.assertEqual(redact_sensitive_text(credential), '[REDACTED TOKEN]')

    def test_oauth_callback_csrf_owner_and_code_replay(self):
        self.login()
        self.save_scope()
        client_id, secret = self.oauth_client()
        for change in ({'redirect_uri':'https://evil.test/callback'}, {'code_challenge_method':'plain'}, {'resource':'https://evil.test/mcp'}, {'scope':'write'}):
            result = self.client.get('/mcp/oauth/authorize', params=self.authorization_params(client_id, **change), follow_redirects=False)
            self.assertEqual(result.status_code, 400)
            self.assertNotIn('location',result.headers)
        self.assertEqual(self.client.get('/mcp/oauth/authorize', params=self.authorization_params(client_id),follow_redirects=False).status_code,303)
        page = self.client.get('/mcp/oauth/consent')
        nonce = re.search('name="nonce" value="([^"]+)"',page.text).group(1)
        for csrf,reviewed in [('bad','yes'),(self.csrf(page),'no')]:
            self.assertEqual(self.client.post('/mcp/oauth/consent', data={'csrf':csrf,'nonce':nonce,'decision':'approve','reviewed':reviewed},follow_redirects=False).status_code,400)
        self.assertEqual(self.approve(self.authorization_params(client_id),decision='deny')['error'],['access_denied'])
        code = self.approve(self.authorization_params(client_id))['code'][0]
        result = self.exchange(client_id,secret,code)
        access = result.json()['access_token']
        self.assertEqual(self.exchange(client_id,secret,code).status_code,400)
        self.assertEqual(self.rpc(access,'tools/list').status_code,401)
        self.client.cookies.clear()
        self.login('other','other-password')
        self.assertEqual(self.client.get('/mcp/oauth/authorize',params=self.authorization_params(client_id),follow_redirects=False).status_code,403)

    def test_oauth_scope_revision_and_revocation(self):
        self.login()
        self.save_scope()
        client_id, secret = self.oauth_client()
        code = self.approve(self.authorization_params(client_id))['code'][0]
        result = self.exchange(client_id,secret,code).json()
        self.save_scope(enabled_tools=['get_health'])
        self.assertEqual(self.rpc(result['access_token'],'tools/list').status_code,401)
        self.assertEqual(self.client.post('/mcp/oauth/token',data={'grant_type':'refresh_token','refresh_token':result['refresh_token']},auth=(client_id,secret)).status_code,400)
        code = self.approve(self.authorization_params(client_id))['code'][0]
        new = self.exchange(client_id,secret,code).json()
        self.assertEqual([t['name'] for t in self.rpc(new['access_token'],'tools/list').json()['result']['tools']],['get_health'])
        page = self.page()
        self.assertEqual(self.client.post('/settings/mcp/oauth/revoke',data={'csrf':self.csrf(page),'confirm':'yes'},follow_redirects=False).status_code,303)
        self.assertEqual(self.rpc(new['access_token'],'tools/list').status_code,401)

    def test_oauth_expiration_individual_revoke_and_client_rotation(self):
        self.login()
        self.save_scope()
        client_id, secret = self.oauth_client()
        code = self.approve(self.authorization_params(client_id))['code'][0]
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute('UPDATE dashboard_mcp_oauth_codes SET expires_at=0')
        self.assertEqual(self.exchange(client_id,secret,code).status_code,400)
        code = self.approve(self.authorization_params(client_id))['code'][0]
        tokens = self.exchange(client_id,secret,code).json()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE dashboard_mcp_tokens SET expires_at='2000-01-01T00:00:00+00:00'")
        self.assertEqual(self.rpc(tokens['access_token'],'tools/list').status_code,401)
        rotated = self.client.post('/mcp/oauth/token',data={'grant_type':'refresh_token','refresh_token':tokens['refresh_token']},auth=(client_id,secret)).json()
        self.assertEqual(self.rpc(rotated['access_token'],'tools/list').status_code,200)
        page = self.page()
        self.assertEqual(self.client.post('/settings/mcp/tokens/1/revoke',data={'csrf':self.csrf(page),'confirm':'yes'},follow_redirects=False).status_code,303)
        self.assertEqual(self.rpc(rotated['access_token'],'tools/list').status_code,401)
        self.assertEqual(self.client.post('/mcp/oauth/token',data={'grant_type':'refresh_token','refresh_token':rotated['refresh_token']},auth=(client_id,secret)).status_code,400)
        code = self.approve(self.authorization_params(client_id))['code'][0]
        tokens = self.exchange(client_id,secret,code).json()
        page = self.page()
        response = self.client.post('/settings/mcp/oauth/client',data={'csrf':self.csrf(page),'confirm':'yes','rotate':'yes'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.rpc(tokens['access_token'],'tools/list').status_code,401)
        self.assertEqual(self.client.post('/mcp/oauth/token',data={'grant_type':'refresh_token','refresh_token':tokens['refresh_token']},auth=(client_id,secret)).status_code,401)

    def test_lifecycle_scope_and_audit(self):
        self.login()
        page = self.page()
        self.assertIn("MCP Connections", page.text)
        self.assertIn("Disabled", page.text)
        self.assertNotIn("Private guide", page.text)
        self.assertNotIn("foreign", page.text)
        self.save_scope()
        token = self.create_token()
        self.assertEqual(redact_sensitive_text(token), "[REDACTED TOKEN]")
        with sqlite3.connect(self.database) as db:
            self.assertNotIn(token, str(db.execute("SELECT * FROM dashboard_mcp_tokens").fetchall()))
        self.assertEqual(self.rpc(token, "initialize", {"protocolVersion": "2025-11-25"}).json()["result"]["serverInfo"]["name"], "broeden-readonly")
        self.assertEqual(self.rpc(token, "notifications/initialized", rid=None).status_code, 202)
        tools = self.rpc(token, "tools/list").json()["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"get_health", "list_channels", "search_messages", "search_knowledge"})
        health = self.rpc(token, "tools/call", {"name": "get_health", "arguments": {}})
        self.assertEqual(health.status_code, 200)
        self.assertFalse(health.json()["result"].get("isError", False))
        channels = self.rpc(token, "tools/call", {"name": "list_channels", "arguments": {}})
        self.assertEqual({r["id"] for r in json.loads(channels.json()["result"]["content"][0]["text"])["data"]["rows"]}, {"10","30"})
        messages = self.rpc(token, "tools/call", {"name":"search_messages","arguments":{"query":"test"}})
        self.assertEqual([r["excerpt"] for r in json.loads(messages.json()["result"]["content"][0]["text"])["data"]["rows"]], ["test approved"])
        knowledge = self.rpc(token, "tools/call", {"name":"search_knowledge","arguments":{"query":"test"}})
        self.assertEqual([r["excerpt"] for r in json.loads(knowledge.json()["result"]["content"][0]["text"])["data"]["rows"]], ["test public answer"])
        with HTTPSConnector(MCPStore(), token).db() as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("CREATE TABLE impossible_write (value TEXT)")
        denied = self.rpc(token, "tools/call", {"name": "get_staff_notes", "arguments": {"user_id": "555"}})
        self.assertTrue(denied.json()["result"]["isError"])
        denied = self.rpc(token, "tools/call", {"name": "search_messages", "arguments": {"channel_id":"12","query":"private-test-secret"}})
        self.assertTrue(denied.json()["result"]["isError"])
        self.assertIn("Connection activity", self.page().text)
        with sqlite3.connect(self.database) as db:
            audit = str(db.execute("SELECT * FROM dashboard_mcp_audit").fetchall())
            self.assertIn("get_health", audit)
            self.assertNotIn(token, audit)
            self.assertNotIn("private-test-secret", audit)
        # A new scoped revision affects an existing token without a reconnect.
        self.save_scope(enabled_tools=["get_health"])
        self.assertEqual([t["name"] for t in self.rpc(token, "tools/list").json()["result"]["tools"]], ["get_health"])
        self.assertEqual(self.rpc(token, "tools/call", {"name": "list_channels", "arguments": {}}).json()["result"]["isError"], True)
        self.save_scope(enabled="")
        self.assertEqual(self.rpc(token, "tools/list").status_code, 401)
        self.save_scope()
        page = self.page()
        self.assertEqual(self.client.post("/settings/mcp/tokens/1/revoke", data={"csrf": self.csrf(page), "confirm": "yes"}, follow_redirects=False).status_code, 303)
        self.assertEqual(self.rpc(token, "tools/list").status_code, 401)

    def test_unauthenticated_request_and_protocol_boundaries(self):
        self.assertEqual(self.client.get("/settings/mcp", follow_redirects=False).status_code, 303)
        self.assertEqual(self.client.post("/mcp", json={}, headers=HEADERS).status_code, 401)
        self.login()
        # Browser session cookies do not authenticate MCP calls.
        self.assertEqual(self.client.post("/mcp", json={}, headers=HEADERS).status_code, 401)
        self.save_scope()
        token = self.create_token()
        self.assertEqual(self.rpc("bedmcp_"+"x"*43, "tools/list").status_code, 401)
        self.assertEqual(self.rpc(token, "tools/list", Origin="https://evil.example").status_code, 403)
        self.assertEqual(self.rpc(token, "tools/list", Accept="text/html").status_code, 406)
        self.assertEqual(self.rpc(token, "tools/list", **{"MCP-Protocol-Version":"1999-01-01"}).status_code, 400)
        self.assertEqual(self.client.get("/mcp", headers={"Authorization":"Bearer "+token}).status_code, 405)
        self.assertEqual(self.client.post("/mcp", content=b"x"*65537, headers={**HEADERS,"Authorization":"Bearer "+token,"Content-Type":"application/json"}).status_code, 413)
        self.assertEqual(self.client.post("/mcp", json=[{}], headers={**HEADERS,"Authorization":"Bearer "+token}).status_code, 400)
        self.assertEqual(self.client.post("/mcp?unused=1", json={},headers={**HEADERS,"Authorization":"Bearer "+token}).status_code, 400)
        self.assertEqual(self.client.post("http://garden.example.test/mcp", json={}, headers={**HEADERS,"Authorization":"Bearer "+token}).status_code, 403)
        self.assertEqual(self.client.post("/mcp", json={"jsonrpc":"2.0","id":9,"method":[]},headers={**HEADERS,"Authorization":"Bearer "+token}).json()["error"]["code"], -32600)
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE dashboard_mcp_tokens SET expires_at='2000-01-01T00:00:00+00:00'")
        self.assertEqual(self.rpc(token, "tools/list").status_code, 401)

    def test_owner_csrf_scope_validation_and_live_revocation(self):
        self.login()
        for change in ({"csrf":"wrong"}, {"confirm":""}, {"channel_ids":"40"}, {"channel_ids":"30"}, {"staff_channel_ids":"10"}, {"knowledge_source_ids":"2"}, {"enabled_tools":["unknown"]}):
            reply = self.client.post("/settings/mcp/scope", data=self.scope_form(**change), follow_redirects=False)
            self.assertEqual(reply.status_code, 400, change)
        self.save_scope()
        token = self.create_token()
        stale = self.scope_form()
        self.save_scope(enabled_tools=["get_health"])
        self.assertEqual(self.client.post("/settings/mcp/scope", data=stale, follow_redirects=False).status_code, 400)
        # The existing credential is rejected if the owner becomes ineligible.
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE dashboard_users SET status='disabled' WHERE id=?", (self.owner_id,))
        self.assertEqual(self.rpc(token, "tools/list").status_code, 401)
        self.client.cookies.clear()
        self.login("other", "other-password")
        self.assertEqual(self.client.get("/settings/mcp").status_code, 403)
        self.assertEqual(self.client.post("/settings/mcp/tokens", data={"label":"no","days":"90"}, follow_redirects=False).status_code, 403)

    def test_failed_audit_withholds_tool_data(self):
        self.login()
        self.save_scope()
        token = self.create_token()
        with patch.object(MCPStore, "audit", side_effect=sqlite3.OperationalError("fake write failure")):
            response = self.rpc(token, "tools/call", {"name":"get_health","arguments":{}})
        self.assertTrue(response.status_code >= 400 or response.json()["result"]["isError"])
        self.assertNotIn("database_status", response.text)

    def test_rate_limit_and_mid_query_revocation(self):
        self.login()
        self.save_scope()
        token = self.create_token()
        with patch('dashboard.mcp_routes.REQUESTS_PER_MINUTE', 2):
            self.assertEqual(self.rpc(token, 'tools/list').status_code, 200)
            self.assertEqual(self.rpc(token, 'tools/list').status_code, 200)
            self.assertEqual(self.rpc(token, 'tools/list').status_code, 429)
        _RATE.clear()

        def revoke_during_read(connector, config):
            MCPStore().revoke(self.owner_id, 1)
            return {'private': 'do not return after revocation'}

        with patch.object(HTTPSConnector, 'get_health', revoke_during_read):
            response = self.rpc(token, 'tools/call', {'name':'get_health','arguments':{}})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn('do not return', response.text)


if __name__ == "__main__":
    unittest.main()
