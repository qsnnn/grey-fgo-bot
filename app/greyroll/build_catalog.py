"""Build a compact public atlas from the project's public reference data."""
from pathlib import Path
import io,json,zipfile
from PIL import Image
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent / "astrbot_plugin_food_fgo"
OUT=ROOT / "public"

def build(check=False):
    doc=json.loads((DATA/'bond-master.json').read_bytes())
    bonds=json.loads((ROOT/'bonds.json').read_bytes())
    seen=set()
    icons=set()
    for sid,ces in bonds.items():
        assert sid.isdecimal() and ces
        for ce in ces:
            assert set(ce)=={'id','icon','name'} and ce['name']
            assert type(ce['id']) is int and ce['id'] not in seen
            seen.add(ce['id'])
            if ce['icon'] is not None:
                assert 0<=ce['icon']<484 and ce['icon'] not in icons
                icons.add(ce['icon'])
    if icons:
        with Image.open(OUT/'bonds.webp') as sheet:
            assert sheet.size==(22*150,22*68)
            sheet.verify()
    ids=doc['servants']
    jp_only=set(doc['jpOnly'])
    catalog={}
    atlas=Image.new('RGB',(22*116,22*116),'#0a1a31')
    with zipfile.ZipFile(DATA/'roster_faces.zip') as z:
        for idx,(sid,row) in enumerate(sorted(ids.items(),key=lambda v:int(v[1]['no']))):
            assert idx<484
            catalog[sid]=dict(no=row['no'],name=row['name'],rarity=row['rarity'],cn=sid not in jp_only,cls=row.get('classId'),icon=idx)
            catalog[sid]['bondCes']=bonds.get(sid,[])
            face=Image.open(io.BytesIO(z.read(sid+'.png'))).convert('RGBA').resize((116,116),Image.Resampling.LANCZOS)
            atlas.paste(face,(idx%22*116,idx//22*116),face)
    path=OUT/'catalog.json'
    if check:
        assert json.loads(path.read_bytes())==catalog
        assert Image.open(OUT/'cards.webp').size==atlas.size
        return
    OUT.mkdir(exist_ok=True)
    atlas.save(OUT/'cards.webp', quality=82, method=5)
    path.write_text(json.dumps(catalog,ensure_ascii=False,separators=(',',':')),encoding='utf8')

if __name__=='__main__':build()
