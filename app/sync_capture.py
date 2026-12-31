"""Build and verify the capture command family together. Never logs in or sends QQ messages."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ROLL = ROOT/'greyroll'
ROLL_FILES = ('server.py','room_core.py','roll_snapshot.py','scan_service.py','public/index.html','public/style.css',
              'public/app.js','public/fx.js','public/replay.js','public/replay.css','public/video.js',
              'public/catalog.json','public/cards.webp',
              'bonds.json','public/bonds.webp')
WEB = ROOT / "sites/qsnnn-connect/strength"
PLUGIN = ROOT / "astrbot_plugin_food_fgo"
OFFLINE = ROOT.parent / "outputs/qs-luck/FGO-强度分析-离线版.html"
MODULES = ("test_bound_capture test_profile_dispatch test_five_star_capture "
           "test_capture_sync test_update_capture test_luck test_strength test_strength_qq test_bond_quartz test_material_gap").split()
JS = ["test-" + name + ".cjs" for name in
      ("chaldea-report","draw-trace","luck","luck-bag","luck-rotations","summon-history","capture-sync","missed-solo")]
ASSETS = ("app.js catalog.js engine.js faces.js index.html poster.js qq.js report-assets.json.gz "
          "report-faces.json.gz report.js scores.js style.css thumbs.js").split()
FILES = [WEB / n for n in ASSETS] + [
    PLUGIN / n for n in ("bond-master.json bond_quartz.py material-master.json material_gap.py "
                         "roster_faces.zip servant_roster.py strength-data.json strength.py group_policy.py main.py").split()
] + [ROOT / n for n in ("linux/update_chaldea_data.py fgo-capture-worker.py fgo-cn-apple-worker.py fgo-jp-worker.py "
                        "connect-agent.py connect-ticket.py astrbot-bridge.mjs").split()]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def store(path, data, check):
    if path.is_file() and path.read_bytes() == data:
        return
    if check:
        raise ValueError(f"需要同步 {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)


def build(check, offline):
    from greyroll.build_catalog import build as build_roll
    build_roll(check)
    # The CLI and the site must consume the very same score table.
    scores = json.loads((PLUGIN / "strength-data.json").read_bytes())
    score_js = "globalThis.LUCK_SCORES=" + json.dumps(scores,ensure_ascii=False,separators=(",",":")) + ";"
    store(WEB/"scores.js", score_js.encode(), check)
    index = WEB / "index.html"
    page = index.read_text("utf8")
    def version(m):
        name = m[2]
        if name not in ASSETS:
            raise ValueError("未登记的页面资源 " + name)
        return m[1] + name + "?v=" + digest((WEB/name).read_bytes())[:16] + '"'
    page = re.sub(r'((?:src|href)=")([\w.-]+\.(?:js|css))(?:\?[^"]*)?"',version,page)
    store(index,page.encode(),check)
    # Offline pages must contain no account login, network dependency or captured data.
    page = page.replace("connect-src 'self'; script-src 'self'", "connect-src 'none'; script-src 'unsafe-inline'")
    page = re.sub(r'<header>.*?</header>', '<header><span class="brand">Grey</span><span>强度分析 · 离线版</span></header>',page,flags=re.S)
    page = re.sub(r'<div id="sources".*?(?=<div id="fileEntry")','',page,flags=re.S)
    page = re.sub(r'<button id="qqSwitch".*?</button>','',page)
    page = re.sub(r'<link rel="stylesheet"[^>]+>',lambda _: '<style>'+(WEB/'style.css').read_text('utf8')+'</style>',page)
    def inline(m):
        name=m[1]
        if name=='qq.js':
            return ''
        code=(WEB/('faces.js' if name=='thumbs.js' else name)).read_text('utf8')
        return '<script>'+code.replace('</script','<\\/script')+'</script>'
    page=re.sub(r'<script[^>]* src="([\w.-]+\.js)[^"]*"></script>',inline,page)
    if re.search(r'<(?:script|link)\b[^>]+(?:src|href)="',page) or 'id="qqEntry"' in page or 'globalThis.Luck =' not in page:
        raise ValueError("离线版资源校验失败")
    snapshot=WEB/'catalog.json'
    if snapshot.exists():
        data=json.loads(snapshot.read_bytes())
        overlay=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
        page=page.replace('</body>', '<script>Luck.installCatalog('+overlay+');</script></body>')
    store(offline,page.encode(),check)


def check_tests():
    venv = ROOT/'data/astrbot/venv/Scripts/python.exe'
    subprocess.run([str(venv) if venv.exists() else sys.executable,'-B','-m','unittest',
                    'test_room_core','test_replay','test_auto_advance','test_scan_service','test_scan_room'],cwd=ROLL,check=True)
    for name in ROLL_FILES:
        item=ROLL/name
        if item.suffix=='.py': compile(item.read_bytes(),str(item),'exec')
        if item.suffix=='.js': subprocess.run(['node','--check',str(item)],check=True)
    for path in FILES:
        if path.suffix=='.py':
            compile(path.read_bytes(),str(path),'exec')
        if path.suffix in ('.js','.mjs'):
            subprocess.run(['node','--check',str(path)],cwd=ROOT,check=True)
    subprocess.run(['node','--test',*JS,'sites/qsnnn-connect/scripts/test-strength-qq.mjs','test_binding_web.mjs'],cwd=ROOT,check=True)
    subprocess.run([str(venv) if venv.exists() else sys.executable,'-m','unittest',*MODULES],
                   cwd=ROOT,env={**os.environ,"PYTHONPATH":str(ROOT),"PYTHONUTF8":"1"},check=True)


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--check',action='store_true',help='只检查，不改写产物')
    args.add_argument('--offline',type=Path,default=OFFLINE)
    opts=args.parse_args()
    build(opts.check,opts.offline)
    check_tests()
    print('抓包各入口与离线版校验通过')
