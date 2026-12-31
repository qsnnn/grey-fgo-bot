"""No QQ connection, CAPTCHA solving or game purchases in this verification suite."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def main():
    checks=[{'name':'linux-native-runtime','passed':sys.platform=='linux'}]
    def command(name,args,env=None):
        result=subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True,timeout=240)
        checks.append({'name':name,'passed':result.returncode==0})
        print(name+(': PASS' if result.returncode==0 else ': FAIL'),flush=True)
        if result.returncode:
            # Test fixtures contain no actual credentials or private state.
            print(result.stdout[-3000:]);print(result.stderr[-3000:])
    # Pure fixtures: a Linux key is generated only inside a private temporary dir.
    with tempfile.TemporaryDirectory() as directory:
        key=Path(directory)/'state.key';key.write_bytes(os.urandom(32));key.chmod(0o600)
        environment={**os.environ,'FGO_CREDENTIAL_KEY_FILE':str(key)}
        command('python-regression',[sys.executable,'-m','unittest','test_bond_quartz','test_material_gap','test_account_book','test_profile_dispatch','test_jp_worker','test_group_reply','test_checkin_reminder','test_cn_direct_api','test_connect_agent','test_bound_capture','test_admin_runtime','test_linux_port','linux.test_housekeeping','test_group_discovery','test_policy_events','linux.test_public_url'],environment)
        command('bili-card-layout',[sys.executable,'-m','unittest','test_bili_card'])
        command('node-regression',['node','--test','food.test.mjs','fgo.test.mjs','onebot.test.mjs','test_admin_sync.mjs','test_bili_card.mjs','test_scythe_reveal.mjs','test_entry_loading.mjs','test_verification_client.mjs'])
        command('capture-sync',[sys.executable,'-m','unittest','test_capture_sync','test_luck','test_strength','test_strength_qq','test_five_star_capture'])
        command('capture-web',['node','--test',*sorted(path.name for path in ROOT.glob('test-*.cjs'))])
        command('self-hosted-binding',['node','test_binding_web.mjs'])
        output=Path(directory)/'report.jsonl'
        with output.open('wb') as stream:
            rendered=subprocess.run([os.environ.get('FGO_STAT_PYTHON','/opt/stat-venv/bin/python'),
                                     str(ROOT/'fgo-capture-worker.py'),'ios',str(ROOT/'fgo-sample.statistics.json')],
                                    cwd=ROOT,env=environment,stdout=stream,stderr=subprocess.PIPE,timeout=180)
        rows=[json.loads(line) for line in output.read_text().splitlines() if line]
        report=next((row for row in rows if row.get('kind')=='report'),None)
        checks.append({'name':'local-statistics-long-image','passed':rendered.returncode==0 and bool(report)})
        if report:
            import base64
            result_dir=Path('/test-results')
            result_dir.mkdir(exist_ok=True)
            (result_dir/'linux-statistics-sample.jpg').write_bytes(base64.b64decode(report['data']))
        from astrbot_plugin_food_fgo.platform_paths import font_path
        checks.append({'name':'cjk-font-installed','passed':font_path().is_file()})
    report={'platform':sys.platform,'python':sys.version.split()[0],'checks':checks,'passed':all(c['passed'] for c in checks),
            'real_qq_messages_sent':0,'game_purchases':0,'ai_gateway':'pending user configuration',
            'server_network_tls_and_real_qq':'pending actual server acceptance'}
    result_dir=Path('/test-results')
    result_dir.mkdir(exist_ok=True)
    (result_dir/'linux-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False))
    return 0 if report['passed'] else 1

if __name__=='__main__': sys.exit(main())
