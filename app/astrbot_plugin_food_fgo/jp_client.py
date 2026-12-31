"""JP file authorization and limited login/blue-apple protocol adapter.

Protocol reference: DNNDHH/F-D-L and DNNDHH/FGO-ADET. No upstream task
runner is executed: summons, presents and other shop operations are excluded.
"""
import os
import base64
import binascii
import gzip
import hashlib
import http.cookiejar
import json
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from uuid import uuid4
from Crypto.Cipher import DES3
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15

PARAM_FILE=Path(os.environ.get('FGO_JP_PARAMETERS', Path(__file__).with_name('jp_app_parameters.json')))
PARAMS=json.loads(PARAM_FILE.read_text(encoding='utf8')) if PARAM_FILE.is_file() else {}
GAME='https://game.fate-go.jp'
VERSION='https://raw.githubusercontent.com/DNNDHH/FGO-VerCode-extractor/JP/VerCode.json'

def decode_account(raw):
    if not PARAMS: raise ValueError('日服授权服务尚未配置。')
    if not 32<=len(raw)<=4096:raise ValueError('日服账号文件大小无效')
    # Unity save files can prepend a little-endian byte length before Base64.
    raw=raw.strip()
    candidates=[raw,raw[2:],raw[4:],raw[1:]]
    value=None
    for candidate in candidates:
        try:
            data=base64.b64decode(candidate,validate=True)
            if len(data)%8:continue
            clear=DES3.new(PARAMS['des_key'].encode(),DES3.MODE_CBC,PARAMS['des_iv'].encode()).decrypt(data)
            value=json.loads(clear.rstrip(bytes(range(0,33))).decode('utf-8'))
            break
        except (ValueError,UnicodeError):continue
    if not isinstance(value,dict):raise ValueError('日服账号文件无法解析，请从已登录的日服客户端重新提取。')
    if not re.fullmatch(r'[0-9]{1,20}',str(value.get('userId',''))):raise ValueError('日服账号数据缺少 userId')
    if any(not isinstance(value.get(k),str) or not 8<=len(value[k])<=512 for k in ('authKey','secretKey')):raise ValueError('日服授权字段无效')
    return {k:str(value[k]) for k in ('userId','authKey','secretKey')}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urllib.parse.urlsplit(newurl)
        if req.get_method()=='GET' and parsed.scheme=='https' and parsed.hostname=='masterdata-update.fate-go.jp' and not parsed.username:
            return super().redirect_request(req,fp,code,msg,headers,newurl)
        raise ValueError('游戏接口发生非预期跳转，已停止')

class JpClient:
    def __init__(self,keys,root):
        if not PARAMS: raise ValueError('日服授权服务尚未配置。')
        self.keys=keys;self.root=Path(root)
        self.opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.headers={'Content-Type':'application/x-www-form-urlencoded','User-Agent':'Dalvik/2.1.0 (Linux; U; Android 15; MuMu Build/AP3A.240905.015)','X-Unity-Version':PARAMS['unity']}
        self.version=None;self.folder=None

    def get_json(self,url):
        with self.opener.open(urllib.request.Request(url,headers=self.headers),timeout=20) as response:
            data=response.read(20*1024*1024)
        return json.loads(data)

    def bootstrap(self):
        import msgpack
        from py3rijndael import RijndaelCbc,paddings
        path=self.root/'jp-version.json'
        version=json.loads(path.read_text()) if path.exists() else None
        if not version or time.time()-version.get('checked_at',0)>21600:
            try:
                candidate=self.get_json(VERSION)
                if not re.fullmatch(r'[0-9.]{3,24}',str(candidate.get('appVer',''))) or not re.fullmatch(r'[A-Fa-f0-9]{1,128}',str(candidate.get('verCode',''))):raise ValueError('日服版本信息无效')
                version={'appVer':str(candidate['appVer']),'verCode':str(candidate['verCode']),'checked_at':time.time()}
                path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.'+uuid4().hex+'.tmp');tmp.write_text(json.dumps(version));tmp.replace(path)
            except Exception:
                if not version:raise ValueError('暂时无法获取日服版本信息，请稍后重试。')
        data=self.get_json(GAME+'/gamedata/top?appVer='+version['appVer'])
        success=self.success(data)
        encrypted=base64.b64decode(success['assetbundle'])
        decoded=RijndaelCbc(PARAMS['bundle_key'].encode(),encrypted[:32],paddings.Pkcs7Padding(16),32).decrypt(encrypted[32:])
        bundle=msgpack.unpackb(gzip.decompress(decoded),raw=False)
        self.folder=bundle['folderName']
        self.version={**version,'dataVer':str(success['dataVer']),'dateVer':str(success['dateVer'])}

    @staticmethod
    def success(data):
        responses=data.get('response',[])
        if not responses:raise ValueError('日服接口没有返回有效结果')
        for response in responses:
            if response.get('resCode')!='00':
                detail=str((response.get('fail') or {}).get('detail','日服接口拒绝请求'))
                # Keep account/session material out of error messages.
                detail=re.sub(r'https?://\S+','',detail)
                raise ValueError('日服接口返回 '+str(response.get('resCode'))+'：'+detail[:150])
        return responses[0].get('success',{})

    def post(self,path,extra=None):
        if path not in ('login/top','shop/purchase'):raise ValueError('不支持的日服操作')
        if not self.version:self.bootstrap()
        values={k:self.version[k] for k in ('appVer','verCode','dataVer','dateVer')}
        values.update(authKey=self.keys['authKey'],userId=self.keys['userId'],lastAccessTime=str(int(time.time())),idempotencyKey=str(uuid4()))
        if path=='login/top':
            pem='\n'.join(line.strip() for line in PARAMS['application_signer'].splitlines() if line.strip())
            values.update(assetbundleFolder=self.folder,
                deviceInfo='MuMu / Android OS 15 / API-35',appCheckErrorMessage='',isTerminalLogin='1',
                userState=str((-int(values['lastAccessTime'])>>2)^(int(values['userId'])&binascii.crc32(self.folder.encode()))))
            signature=pkcs1_15.new(RSA.import_key(pem)).sign(SHA256.new((values['userId']+values['idempotencyKey']).encode()))
            values['idempotencyKeySignature']=base64.b64encode(signature).decode()
        if extra:values.update({k:str(v) for k,v in extra.items()})
        ordered=sorted(values.items());signing='&'.join(k+'='+v for k,v in ordered)+':'+self.keys['secretKey']
        ordered.append(('authCode',base64.b64encode(hashlib.sha1(signing.encode()).digest()).decode()))
        request=urllib.request.Request(GAME+'/'+path+'?_userId='+self.keys['userId'],data=urllib.parse.urlencode(ordered).encode(),headers=self.headers)
        # Purchases are never automatically retried after ambiguous network errors.
        with self.opener.open(request,timeout=30) as response:data=json.loads(response.read(20*1024*1024))
        self.success(data)
        return data

def inventory(data):
    replaced=data.get('cache',{}).get('replaced',{})
    games=replaced.get('userGame',[])
    if len(games)!=1:raise ValueError('未能确认日服角色')
    game=games[0];items={int(i['itemId']):int(i['num']) for i in replaced.get('userItem',[])}
    now=data.get('cache',{}).get('serverTime',int(time.time()))
    missing=max(0,math.ceil((game['actRecoverAt']-now)/300))
    ap=max(0,int(game['actMax'])-missing)+(int(game.get('carryOverActPoint',0)) if missing==0 else 0)
    maximum=int(game['actMax']);full=max(now,float(game['actRecoverAt']))
    resources=dict(ap=ap,ap_max=maximum,full_at=full,next40_at=max(now,full-(maximum-40)*300) if maximum>=40 else None,saplings=items.get(103,0),apples=items.get(104,0),at=now)
    return {'uid':str(game['friendCode']),'ap':ap,'apples':items.get(104,0),'saplings':items.get(103,0),'resources':resources}
