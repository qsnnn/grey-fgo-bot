"""Container service entry points. Production roles require an explicit cutover."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT=Path(os.environ.get('FOOD_FGO_ROOT',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(ROOT))
from astrbot_plugin_food_fgo.group_policy import GroupPolicy,seed_groups

def replace_paths(value):
    if isinstance(value,dict): return {k:replace_paths(v) for k,v in value.items()}
    if isinstance(value,list): return [replace_paths(v) for v in value]
    if isinstance(value,str):
        if value.casefold().startswith('file:///e:'):
            return 'file://'+replace_paths(value[8:])
        for source,target in [('E:/qq-food-fgo-bot','/app'),('E:/FGO-Stat-Exporter/source','/app/vendor/fgo-stat-exporter')]:
            normalized=value.replace('\\','/')
            if normalized.casefold().startswith(source.casefold()): return target+normalized[len(source):]
    return value

def gateway():
    path=Path(os.environ.get('AI_GATEWAY_FILE','/run/secrets/ai-gateway.json'))
    return json.loads(path.read_text()) if path.is_file() else None

def prepare_bot():
    runtime=ROOT/'data/astrbot/runtime'
    config=runtime/'data/cmd_config.json'
    if not config.is_file(): raise RuntimeError('Restore the encrypted state before starting the bot')
    (runtime/'.astrbot').touch(exist_ok=True)
    value=replace_paths(json.loads(config.read_text(encoding='utf-8-sig')))
    value['dashboard']['host']='0.0.0.0'
    value['platform_settings']['enable_id_white_list']=True
    value['platform_settings']['unique_session']=True
    for platform in value['platform']:
        if platform['type']=='aiocqhttp': platform['enable']=False
    ai=gateway()
    for provider in value.get('provider',[]):
        provider['enable']=bool(ai)
        if ai: provider['model']=ai['model']
    for source in value.get('provider_sources',[]):
        if ai:
            if not ai['api_base'].startswith(('https://','http://127.0.0.1','http://localhost')): raise ValueError('Gateway must use HTTPS')
            source['api_base']=ai['api_base']
            source['key']=[ai['key']] if isinstance(source.get('key'),list) else ai['key']
            source['proxy']=''
    os.environ['QS_AI_ENABLED']='1' if ai else '0'
    temporary=config.with_suffix('.tmp')
    temporary.touch(mode=0o600,exist_ok=True)
    temporary.chmod(0o600)
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(config)
    destination=runtime/'data/plugins/astrbot_plugin_food_fgo'
    shutil.copytree(ROOT/'astrbot_plugin_food_fgo',destination,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    policy=GroupPolicy(ROOT/'data/astrbot/group-policy.sqlite')
    seed_groups(policy,ROOT)
    from linux.patch_framework import patch_files
    patch_files(Path(importlib.util.find_spec('astrbot').origin).parent)
    return runtime

def run(command,cwd=ROOT,stdin=None):
    process=subprocess.Popen(command,cwd=cwd,stdin=subprocess.PIPE if stdin else None)
    def stop(*_):
        process.terminate()
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    if stdin:
        process.stdin.write(stdin)
        process.stdin.close()
    return process.wait()

def production_guard():
    if not (ROOT/'data/cutover-approved.json').is_file():
        raise RuntimeError('Production is disabled: stop/drain the Windows bot, export a final snapshot, restore it, then run activate --old-client-stopped')

def main():
    role=sys.argv[1]
    if role=='activate':
        if '--old-client-stopped' not in sys.argv: raise ValueError('Explicit --old-client-stopped is required')
        (ROOT/'data/cutover-approved.json').write_text(json.dumps({'approved_at':time.time(),'old_client_stopped':True}))
        return 0
    if role in {'bot','agent','collector','delivery'}: production_guard()
    if role=='bot': return run(['astrbot','run'],prepare_bot())
    if role=='admin': return run([sys.executable,str(ROOT/'admin-server.py')])
    if role=='agent': return run([sys.executable,'-u',str(ROOT/'connect-agent.py')])
    if role=='web':
        spec=importlib.util.spec_from_file_location('connect_common',ROOT/'connect-common.py')
        common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
        settings=common.config()
        from Crypto.PublicKey import RSA
        import base64
        key=RSA.import_key(settings['private_key']).public_key()
        b64=lambda n:base64.urlsafe_b64encode(n.to_bytes((n.bit_length()+7)//8,'big')).rstrip(b'=').decode()
        public={'kty':'RSA','n':b64(key.n),'e':b64(key.e),'alg':'RSA-OAEP-256','ext':True}
        payload=json.dumps({'token':settings['token'],'publicKey':public,'origin':settings['public_origin']}).encode()
        return run(['node',str(ROOT/'binding-web.mjs')],stdin=payload)
    if role=='collector':
        directory=ROOT/'data/bili-preview/windows-x64-jre/dynamic-bot'
        for source in (ROOT/'vendor/dynamic-bot').rglob('*'):
            if source.is_file():
                target=directory/source.relative_to(ROOT/'vendor/dynamic-bot')
                target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists(): shutil.copy2(source,target)
        return run(['java','-jar','dynamic-bot.jar'],directory)
    if role=='delivery': return run([sys.executable,'-u',str(ROOT/'watch-bili-preview.py'),'--since','0'])
    if role=='verify': return run([sys.executable,str(ROOT/'linux/verify.py')])
    raise ValueError('Unknown service role')

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as error:
        print('Service not started: '+type(error).__name__+'. Review deployment prerequisites.',file=sys.stderr)
        sys.exit(1)
