"""Build the public skill-cost catalogue from Chaldea's installed dataset."""
import argparse
import json
from pathlib import Path

def build(source):
    def read(name):return json.loads((source/name).read_text(encoding='utf-8'))
    mapping={}
    for path in source.glob('mappingData.*.json'):mapping.update(read(path.name))
    def name(value,category):return mapping.get(category,{}).get(value,{}).get('CN') or value
    servants={}
    for path in source.glob('servants.*.json'):
        for row in read(path.name):
            if row.get('collectionNo',0)<=0:continue
            if row.get('type','normal') not in ('normal','heroine') and row['id'] not in (600710,2501500,1002100,505700):continue
            servants[str(row['id'])]={'no':row['collectionNo'],'name':name(row['name'],'svt_names'),
                                      'skillMaterials':row.get('skillMaterials',{})}
    items={str(row['id']):name(row['name'],'item_names') for row in read('items.json') if row.get('type')=='skillLvUp'}
    items['1']='QP'
    version=read('version.json')
    return {'source':'https://github.com/chaldea-center/chaldea-data','timestamp':version['timestamp'],
            'utc':version['utc'],'servants':servants,'items':items}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);args=p.parse_args()
    out=Path(__file__).parent/'astrbot_plugin_food_fgo/material-master.json';value=build(args.source)
    out.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(json.dumps({'servants':len(value['servants']),'items':len(value['items']),'version':value['utc'],'bytes':out.stat().st_size}))
