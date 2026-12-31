import os
from pathlib import Path
import sys

def stat_python():
    return os.environ.get('FGO_STAT_PYTHON', sys.executable if os.name=='nt' else '/opt/stat-venv/bin/python')

def exporter_source():
    return Path(os.environ.get('FGO_SOURCE_ROOT',str(Path(__file__).resolve().parents[2]/'vendor/fgo-stat-exporter') if os.name=='nt' else '/app/vendor/fgo-stat-exporter'))

def resources_root():
    default=Path(sys.prefix).parent/'local-data/resources' if os.name=='nt' else Path('/app/vendor/fgo-resources')
    return Path(os.environ.get('FGO_RESOURCE_ROOT',default))

def font_path(bold=False,regular=False):
    variable='FGO_REGULAR_FONT' if regular else 'FGO_CJK_BOLD_FONT' if bold else 'FGO_CJK_FONT'
    configured=os.environ.get(variable)
    if configured: return Path(configured)
    if os.name=='nt':
        return Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('arial.ttf' if regular else 'msyhbd.ttc' if bold else 'msyh.ttc')
    return Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf' if regular else
                '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc' if bold else
                '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')

def launch_browser(playwright):
    options={'headless':True}
    if os.environ.get('FGO_BROWSER_EXECUTABLE'): options['executable_path']=os.environ['FGO_BROWSER_EXECUTABLE']
    elif os.name=='nt': options['channel']='msedge'
    return playwright.chromium.launch(**options)
