"""Generate public bond metadata from a current Chaldea game-data folder."""
import argparse
import json
from pathlib import Path

def build(source):
    def read(path):return json.loads(path.read_text(encoding='utf-8'))
    mapping={}
    for path in source.glob('mappingData.*.json'):mapping.update(read(path))
    servants={}
    for path in source.glob('servants.*.json'):
        for row in read(path):
            if row.get('collectionNo',0)<=0:continue
            if row.get('type','normal') not in ('normal','heroine') and row['id'] not in (600710,2501500,1002100,505700):continue
            servants[str(row['id'])]={'no':row['collectionNo'],'name':mapping.get('svt_names',{}).get(row['name'],{}).get('CN',row['name']),'rarity':row.get('rarity',0)}
    return {'source':'https://github.com/chaldea-center/chaldea-data','version':read(source/'version.json')['utc'],'servants':servants}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);args=p.parse_args()
    out=Path(__file__).parent/'astrbot_plugin_food_fgo/bond-master.json';value=build(args.source)
    out.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8');print('Generated public bond master:',len(value['servants']))
