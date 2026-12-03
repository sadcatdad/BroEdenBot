"""Synthetic fixture tests: never read real server content or credentials."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.broeden_mcp import Connector, Protocol, ToolError, readable_db

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from broeden_mcp_connect import connector_command, PUBLIC_KNOWLEDGE_IDS_CODE  # noqa: E402


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.state = self.root / 'state'
        self.state.mkdir()
        self.path = self.root / 'mcp-owner.json'
        self.config = dict(owner_id=1, guild_id='100', channel_ids=['10','11','12','13'],
                           staff_channel_ids=['20'], voice_channel_ids=['30'],
                           knowledge_source_ids=['1','2','3'], allow_staff_notes=True,
                           allow_bank_totals=True, allow_configuration=True, allow_ai_usage=True)
        self.save_config()
        self.root.joinpath('service.env').write_text('GUILD_ID=100\nMESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS=11\nAI_MONTHLY_BUDGET_USD=10\nDISCORD_TOKEN=private-fake-token\n')
        self.now = datetime.now(timezone.utc).isoformat()
        self.main_db = self.state / 'data.db'
        with sqlite3.connect(self.main_db) as db:
            db.executescript('''
            CREATE TABLE dashboard_users(id INTEGER PRIMARY KEY, role TEXT, status TEXT, auth_provider TEXT, access_source TEXT);
            INSERT INTO dashboard_users VALUES (1,'owner','active','password','legacy');
            CREATE TABLE bot_settings(key TEXT, value TEXT, updated_at TEXT);
            INSERT INTO bot_settings VALUES ('message_context_excluded_channel_ids','[13]','today'),('GUILD_ID','100','today'),('DISCORD_TOKEN','not-to-be-returned','today'),('VC_EXCLUDED_USER_IDS','9','today');
            CREATE TABLE dashboard_discord_channels(id TEXT, guild_id TEXT, name TEXT, type TEXT, updated_at TEXT,parent_id TEXT);
            INSERT INTO dashboard_discord_channels VALUES ('10','100','general','text','today',NULL),('11','100','excluded','text','today',NULL),('12','100','thread','text','today','11'),('13','100','excluded','text','today',NULL),('20','100','staff','text','today',NULL),('30','100','voice','voice','today',NULL);
            ALTER TABLE dashboard_discord_channels ADD COLUMN parent_name TEXT;
            ALTER TABLE dashboard_discord_channels ADD COLUMN nsfw INTEGER DEFAULT 0;
            ALTER TABLE dashboard_discord_channels ADD COLUMN position INTEGER DEFAULT 0;
            CREATE TABLE stats_message_activity(guild_id INTEGER,channel_id INTEGER,user_id INTEGER,display_name TEXT,username TEXT,activity_date TEXT,message_count INTEGER);
            CREATE TABLE vc_sessions(guild_id INTEGER,channel_id INTEGER,user_id INTEGER,left_at TEXT,duration_seconds INTEGER,counted_seconds INTEGER,ignored_at TEXT);
            CREATE TABLE staff_notes(id INTEGER,guild_id INTEGER,target_user_id INTEGER,target_display_name TEXT,note TEXT,created_by_id INTEGER,created_at TEXT,updated_at TEXT,is_deleted INTEGER);
            CREATE TABLE ai_kb_sources(id INTEGER PRIMARY KEY,source_name TEXT,source_visibility TEXT,ai_enabled INTEGER);
            INSERT INTO ai_kb_sources VALUES (1,'Public guide','public',1),(2,'Staff guide','staff',1),(3,'Disabled guide','public',0);
            CREATE TABLE ai_kb_chunks(id INTEGER,source_id INTEGER,source_visibility TEXT,ai_enabled INTEGER,section_title TEXT,content TEXT,updated_at TEXT);
            INSERT INTO ai_kb_chunks VALUES (1,1,'public',1,'Rules','hello world','today'),(2,2,'staff',1,'Private','hello secret','today'),(3,3,'public',1,'Disabled','hello disabled','today');
            CREATE TABLE ai_usage_logs(guild_id TEXT,created_at TEXT,source_command TEXT,model_used TEXT,success INTEGER,blocked_by_budget INTEGER,total_tokens INTEGER,estimated_cost_usd REAL,error_message TEXT);
            ''')
            db.executemany('INSERT INTO stats_message_activity VALUES (?,?,?,?,?,?,?)',[(100,10,8,'Alice','alice',self.now[:10],4),(100,11,9,'Excluded','excluded',self.now[:10],50),(999,10,9,'Other guild','other',self.now[:10],100)])
            db.executemany('INSERT INTO vc_sessions VALUES (?,?,?,?,?,?,?)',[(100,30,8,self.now,100,90,None),(100,30,9,self.now,10000,9000,None),(100,30,8,self.now,10000,9000,self.now)])
            db.execute('INSERT INTO staff_notes VALUES (1,100,8,\'Alice\',\'Staff note\',1,?,NULL,0)',(self.now,))
            db.execute('INSERT INTO ai_usage_logs VALUES (\'100\',?,\'ask\',\'gemini-test\',0,0,100,.01,\'private error\')',(self.now,))
        with sqlite3.connect(self.state/'message_context.db') as db:
            db.execute('CREATE TABLE message_context_messages(id INTEGER PRIMARY KEY,guild_id TEXT,channel_id TEXT,parent_channel_id TEXT,channel_name TEXT,message_id TEXT,author_id TEXT,author_name TEXT,timestamp TEXT,content TEXT,source TEXT,is_deleted INTEGER,is_bot INTEGER,is_webhook INTEGER)')
            messages = [('100','10',None,'hello API_KEY=should-redact',0,0,0),('999','10',None,'hello cross guild',0,0,0),('100','11',None,'hello excluded',0,0,0),('100','12','11','hello thread',0,0,0),('100','13',None,'hello excluded persisted',0,0,0),('100','10',None,'hello deleted',1,0,0),('100','10',None,'hello bot',0,1,0),('100','10',None,'hello webhook',0,0,1),('100','20',None,'hello staff',0,0,0)]
            db.executemany('INSERT INTO message_context_messages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',[(i,g,ch,p,'channel',str(i+1000),'8','Alice',self.now,content,'live_discord',d,b,w) for i,(g,ch,p,content,d,b,w) in enumerate(messages,1)])
        with sqlite3.connect(self.state/'staff_context.db') as db:
            db.execute('CREATE TABLE staff_context_messages(id INTEGER PRIMARY KEY,guild_id INTEGER,channel_id INTEGER,channel_name TEXT,message_id INTEGER,author_id INTEGER,author_name TEXT,timestamp TEXT,content TEXT,source TEXT,deleted INTEGER)')
            db.execute('INSERT INTO staff_context_messages VALUES (1,100,20,\'staff\',2000,8,\'Alice\',?,\'hello staff\',\'live_discord\',0)',(self.now,))
        with sqlite3.connect(self.state/'brobank.db') as db:
            db.executescript("CREATE TABLE bank_transactions(type TEXT,amount REAL,note TEXT); INSERT INTO bank_transactions VALUES ('contribution',10,'secret note'),('expense',3,'secret note'),('adjustment',-1,'secret note');")
        self.connector = Connector(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def save_config(self):
        self.path.write_text(json.dumps(self.config))
        self.path.chmod(0o600)

    def data(self,name,**args):
        return self.connector.call(name,args)['data']

    def test_all_tools_and_explicit_scopes(self):
        self.assertEqual(len(self.connector.list_tools()),12)
        self.assertEqual(self.data('get_message_activity')['total_messages'],4)
        self.assertEqual(self.data('find_members',query='Alice')['rows'][0]['user_id'],'8')
        self.assertEqual(self.data('get_voice_activity')['rows'][0]['duration_seconds'],100)
        self.assertEqual(self.data('get_staff_notes',user_id='8')['rows'][0]['note'],'Staff note')
        self.assertEqual(self.data('search_staff_messages',query='hello')['returned'],1)
        self.assertEqual(self.data('search_knowledge',query='hello')['returned'],1)
        self.assertEqual(self.data('get_ai_usage')['rows'][0]['failures'],1)
        self.assertNotIn('private error',str(self.data('get_ai_usage')))
        cfg=str(self.data('get_configuration'))
        self.assertIn('AI_MONTHLY_BUDGET_USD',cfg)
        self.assertNotIn('private-fake-token',cfg)
        self.assertNotIn('not-to-be-returned',cfg)
        self.assertEqual(self.data('get_bank_totals')['balance'],6)
        self.assertEqual(self.data('list_channels')['returned'],3)
        with patch('scripts.broeden_mcp.socket.create_connection', side_effect=OSError):
            self.assertEqual(self.data('get_health')['database_status']['data.db'],'readable')

    def test_archive_filters_and_redaction(self):
        rows=self.data('search_messages',query='hello')['rows']
        self.assertEqual(len(rows),1)
        self.assertIn('[REDACTED]',rows[0]['excerpt'])
        self.assertNotIn('should-redact',rows[0]['excerpt'])
        self.assertEqual(rows[0]['jump_url'],'https://discord.com/channels/100/10/1001')
        for channel in ['11','12','13','20','99']:
            with self.assertRaises(ToolError):
                self.data('search_messages',channel_id=channel)
        self.assertEqual(self.data('search_messages',query="' OR 1=1 --")['returned'],0)
        self.assertEqual(self.data('search_messages',query='hello',offset=1)['returned'],0)

    def test_reauthorize_on_every_call_and_fail_closed(self):
        self.config['channel_ids']=[]
        self.config['allow_staff_notes']=False
        self.save_config()
        self.assertNotIn('search_messages',[item['name'] for item in self.connector.list_tools()])
        with self.assertRaises(ToolError):
            self.data('get_staff_notes',user_id='8')
        with sqlite3.connect(self.main_db) as db:
            db.execute("UPDATE dashboard_users SET status='disabled'")
        with self.assertRaises(ToolError):
            self.data('get_health')

    def test_invalid_request_and_config(self):
        for args in ({'limit':100},{'limit':True},{'days':0},{'sql':'DROP TABLE x'},{'channel_id':'10; select 1'},{'query':''},{}):
            with self.assertRaises(ToolError):
                self.connector.call('search_messages',args)
        with self.assertRaises(ToolError):
            self.connector.call('execute_sql',{})
        self.path.chmod(0o644)
        with self.assertRaises(ToolError):
            self.connector.list_tools()
        self.path.chmod(0o600)
        self.config['guild_id']='999'
        self.save_config()
        with self.assertRaises(ToolError):
            self.connector.list_tools()

    def test_historical_window_and_audit(self):
        with sqlite3.connect(self.state/'message_context.db') as db:
            db.execute("INSERT INTO message_context_messages VALUES (99,'100','10',NULL,'general','1099','8','Alice','2020-06-05T10:00:00+00:00','historical evidence','imported_csv',0,0,0)")
        self.assertEqual(self.data('search_messages',query='historical',days=30)['returned'],0)
        historical=self.data('search_messages',query='historical',days=30,before_date='2020-07-01')
        self.assertEqual(historical['rows'][0]['message_id'],'1099')
        self.assertEqual(historical['window_end_utc_exclusive'],'2020-07-01T00:00:00+00:00')
        with self.assertRaises(ToolError):
            self.data('search_messages',query='private fake query',before_date='2020-02-31')
        audit_path=self.root/'mcp-audit.log'
        self.assertEqual(audit_path.stat().st_mode & 0o777,0o600)
        entries=[json.loads(line) for line in audit_path.read_text().splitlines()]
        self.assertEqual(entries[-1]['outcome'],'failed')
        self.assertNotIn('historical evidence',audit_path.read_text())
        self.assertNotIn('private fake query',audit_path.read_text())
        audit_path.chmod(0o644)
        with self.assertRaises(ToolError):
            self.data('get_bank_totals')

    def test_database_backend_cannot_write(self):
        db=readable_db(self.main_db)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('DELETE FROM dashboard_users')
            db.execute('PRAGMA query_only=OFF')
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('DELETE FROM dashboard_users')
        finally:
            db.close()

    def test_protocol_stdio(self):
        requests=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}}}, {'jsonrpc':'2.0','method':'notifications/initialized'}, {'jsonrpc':'2.0','id':2,'method':'tools/list'}, {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'search_messages','arguments':{'query':'hello'}}}, {'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'execute_sql'}}, {'jsonrpc':'2.0','id':5,'method':'resources/list'}]
        process=subprocess.run([sys.executable,'-B','scripts/broeden_mcp.py','--config',str(self.path)],input='\n'.join(json.dumps(r) for r in requests)+'\n',capture_output=True,text=True,timeout=10,check=True)
        responses=[json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual([r['id'] for r in responses],[1,2,3,4,5])
        self.assertEqual(responses[0]['result']['protocolVersion'],'2025-11-25')
        self.assertTrue(all(t['annotations']['readOnlyHint'] for t in responses[1]['result']['tools']))
        self.assertEqual(json.loads(responses[2]['result']['content'][0]['text'])['data']['returned'],1)
        self.assertTrue(responses[3]['result']['isError'])
        self.assertEqual(responses[4]['error']['code'],-32601)
        self.assertNotIn('hello',process.stderr)
        self.assertNotIn('should-redact',process.stderr)

    def test_setup_default_deny_and_no_overwrite(self):
        self.path.unlink()
        command=[sys.executable,'-B','scripts/broeden_mcp_setup.py','--config',str(self.path)]
        process=subprocess.run(command,input='\n'*8+'y\n',capture_output=True,text=True,timeout=10,check=True)
        self.assertIn('Enabled tools: get_health, list_channels',process.stdout)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        initial=self.path.read_bytes()
        self.assertEqual(len(Connector(self.path).list_tools()),2)
        again=subprocess.run(command,input='',capture_output=True,text=True,timeout=10)
        self.assertEqual(again.returncode,1)
        self.assertEqual(self.path.read_bytes(),initial)
        checked=subprocess.run(command+['--check'],capture_output=True,text=True,timeout=10,check=True)
        self.assertIn('get_health, list_channels',checked.stdout)

    def test_live_committed_wal_is_visible(self):
        database=self.state/'message_context.db'
        writer=sqlite3.connect(database)
        try:
            self.assertEqual(writer.execute('PRAGMA journal_mode=WAL').fetchone()[0],'wal')
            writer.execute("INSERT INTO message_context_messages VALUES (99,'100','10',NULL,'general','1099','8','Alice',?,'fresh WAL row','live_discord',0,0,0)",(self.now,))
            writer.commit()
            self.assertEqual(self.data('search_messages',query='fresh WAL row')['returned'],1)
        finally:
            writer.close()

    def test_handshake_required(self):
        protocol=Protocol(self.connector)
        response=protocol.handle({'jsonrpc':'2.0','id':2,'method':'tools/list'})
        self.assertIn('error',response)

    def test_public_knowledge_id_helper(self):
        # Mirror the deployed source checkout while using only synthetic data.
        self.root.joinpath('source').symlink_to(Path(__file__).resolve().parents[1], target_is_directory=True)
        process = subprocess.run([sys.executable, '-B', '-c', PUBLIC_KNOWLEDGE_IDS_CODE], cwd=self.root, capture_output=True, text=True, timeout=10, check=True)
        self.assertEqual(process.stdout.strip(), '1')
        command = connector_command(['ssh', '-tt', 'host'], '~/broedenbot', public_knowledge_ids=True)
        self.assertIn('-T', command)
        self.assertIn('BatchMode=yes', command)
        self.assertIn("source_visibility=", command[-1])

    def test_ssh_command_uses_no_pty(self):
        command=connector_command(['ssh','-tt','host'],'~/broedenbot')
        self.assertIn('-T',command)
        self.assertNotIn('-tt',command)
        self.assertIn('BatchMode=yes',command)
        self.assertIn('"$HOME"/broedenbot',command[-1])
        self.assertNotIn('sudo',command[-1])
        setup_command=connector_command(['ssh','-tt','host'],'~/broedenbot',setup=True)
        self.assertIn('-t',setup_command)
        self.assertNotIn('BatchMode=yes',setup_command)
        self.assertIn('broeden_mcp_setup.py --config mcp-owner.json',setup_command[-1])
        replay=connector_command(['ssh','-tt','host'],'~/broedenbot',setup_from_stdin=True)
        self.assertIn('-T',replay)
        self.assertIn('BatchMode=yes',replay)
        self.assertTrue(replay[-1].endswith('broeden_mcp_setup.py --config mcp-owner.json'))
        checked=connector_command(['ssh','-tt','host'],'~/broedenbot',check=True)
        self.assertIn('BatchMode=yes',checked)
        self.assertTrue(checked[-1].endswith('--check'))


if __name__=='__main__':
    unittest.main()
