"""Build offline scoring tables from public exports. Run at repository root."""
import json,math,sys
from pathlib import Path
from collections import Counter,defaultdict
d=Path(sys.argv[1])
root=Path('astrbot_plugin_food_fgo')
b=json.loads((root/'bond-master.json').read_bytes())['servants']
h=(d/'app.html').read_text(encoding='utf8')
teams=json.JSONDecoder().raw_decode(h.split('var all_total_arr = ')[1])[0]
counts=Counter()
quests=defaultdict(set)
for key,v in teams.items():
    n=int(key[2:6])
    # AppMedia's own identifiers diverge from the in-game collection numbers.
    if n==391:n=392
    elif n==392:n=391 if key.startswith('02') else 393
    elif n==411:n=413
    elif n==424:n=425
    elif n==442:n=444
    elif n==393 or 413<=n<=415 or 436<=n<=441 or 444<=n<=451 or 460<=n<=465:n+=1
    counts[n]+=int(v['all_cnt'])
    quests[n].update(k for k,c in v['quest_cnt'].items() if c>0)
assert counts[316]>10000 and counts[284]>5000 and counts[391]!=counts[393]
def mechanics(x):
    # Highest available regional skill upgrades; don't sum variants of the same slot.
    skills={}
    for sk in x['skills']:
        i=sk['num']
        if i in (1,2,3) and sk.get('priority',0)>skills.get(i,{}).get('priority',-1):skills[i]=sk
    charge=self_np=buff=utility=0
    for sk in skills.values():
        for f in sk['functions']:
            if not f['svals']:continue
            v=f['svals'][-1].get('Value',0)
            party=f['funcTargetType'] in ('ptOne','ptAll','ptOtherFull','ptFull')
            if f['funcType']=='gainNp':
                if party:charge+=min(v/100,100)
                else:self_np+=min(v/100,100)
            for effect in f['buffs']:
                kind=effect['type']
                if kind in ('upAtk','upNpdamage','upCommandall','upDamage','upSpecialdefence','upCriticaldamage','buffRate','upDropnp'):
                    buff+=min(0.6,max(0,v/1000))*(1 if party else .55)
                if kind in ('invincible','avoidance','avoidanceIndividuality','pierceInvincible','avoidanceAttack','breakAvoidance','shortenSkill','upNpperturn','upTolerance'):
                    utility+=1
            if f['funcType'] in ('shortenSkill','subState','subStateShort','gainNpBuff'):utility+=1
    skill=min(1,.12+min(charge,70)/115+min(self_np,100)/240+min(buff,1.3)*.32+min(3,utility)*.05)
    # OC1 only. Preserve NP-level scaling, exclude overcharge / conditional multipliers.
    nps=sorted(x['noblePhantasms'],key=lambda v:v.get('priority',0),reverse=True)
    curve=[];label='无可比倍率'
    for np in nps[:1]:
        for f in np['functions']:
            vals=[v.get('Value',0) for v in f['svals']]
            if len(vals)!=5 or not 0<vals[0]<=vals[-1] or sorted(vals)!=vals:continue
            if f['funcType'].startswith('damageNp') and vals[-1]<=100000:
                label='伤害';curve=[i/10 for i in vals];break
            if curve or vals[0]==vals[-1]:continue
            for fx in f['buffs']:
                tag={'upAtk':'攻击','upNpdamage':'宝威','upDefence':'防御','upCriticaldamage':'暴击','upCommandall':'色卡'}.get(fx['type'])
                if tag and vals[-1]<=5000:label=tag;curve=[i/10 for i in vals];break
            if f['funcType']=='gainNp':label='充能';curve=[i/100 for i in vals]
    return skill,charge,label,curve
data={}
for region in ('CN','JP'):
    rows={}
    for x in json.loads((d/(region+'.json')).read_bytes()):
        sid=str(x['id']);n=x['collectionNo']
        if not n or x['type'] not in ('normal','heroine'):continue
        skill,charge,label,curve=mechanics(x)
        used=counts[n];breadth=len(quests[n])
        heat=math.log1p(used)/math.log1p(max(counts.values()))
        reach=math.sqrt(breadth/max(map(len,quests.values())))
        # Small historical CN proxy only. No invented search or server usage counts.
        cn={37:2,284:1.8,16:1.6,215:1.4,150:1.2}.get(n,0) if region=='CN' else 0
        base=round(min(100,48*heat+24*reach+28*skill+cn),1)
        core=charge>=50 and heat>=.8 and reach>=.55 and base>=72
        weight=.08 if core else .22 if label!='伤害' else .9
        rows[sid]=dict(no=n,name=b.get(sid,{}).get('name',x['name']),rarity=x['rarity'],base=base,core=core,
            used=used,quests=breadth,skill=round(skill*28,1),cn=cn,label=label,curve=curve,weight=weight)
    data[region]=rows
    print(region,len(rows),[(v['name'],v['base']) for v in rows.values() if v['core']])
    print(Counter(v['label'] for v in rows.values()))
    assert rows['2800100']['core'] and rows['2800100']['curve']==[300,400,450,475,500]
(root/'strength-data.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
