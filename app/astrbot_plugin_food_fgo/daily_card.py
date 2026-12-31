"""Full-page user-supplied Gray artwork with translucent white report panels."""
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .platform_paths import font_path
from .group_daily import TZ


def render_daily(report, analysis, path):
    W,M,G=1440,54,26
    inner=W-2*M;col=(inner-G)//2
    blue,ink,muted='#0875a5','#101318','#303a43'
    fonts={n:ImageFont.truetype(str(font_path(bold=n>=28)),round(n*1.2)) for n in (20,23,25,28,32,38,48,64)}
    def wrap(text,width,size):
        lines=[]
        for para in str(text).split('\n'):
            line=''
            for c in para:
                if line and fonts[size].getlength(line+c)>width:lines.append(line);line=c
                else:line+=c
            lines.append(line)
        return lines
    def entry(title,text,width,size=25):
        titles=wrap(title,width-64,28);lines=wrap(text,width-64,size)
        return dict(title=titles,lines=lines,size=size,h=48+len(titles)*50+18+len(lines)*(fonts[size].size+15)+28)
    topics=[entry(t['title'],t['summary'],col) for t in analysis.get('topics',[])]
    quotes=[entry(q['name'],'“'+q['text']+'”',col) for q in analysis.get('quotes',[])]
    honors=[]
    for h in analysis.get('honors',[])[:5]:
        badge=wrap(h['title'],col-64,25)
        names=wrap(h['name'],col-64,28)
        lines=wrap(h['reason'],col-64,23)
        inline=len(names)==len(badge)==1 and fonts[28].getlength(names[0])+fonts[25].getlength(badge[0])+48<=col-64
        header=50 if inline else len(names)*50+len(badge)*44
        honors.append(dict(name=names,badge=badge,lines=lines,inline=inline,h=44+header+18+len(lines)*(fonts[23].size+14)+26))
    if not topics:topics=[entry('等待更多讨论','当前可分析内容不足，暂未提炼出有依据的话题。',col)]
    if not quotes:quotes=[entry('保留真实原话','本次没有适合展示的原文摘录，积累更多聊天后再看。',col)]
    overview=entry('01  今日概览',analysis['overview'],inner,28)
    title_h=84+sum(h['h']+16 for h in honors) if honors else 0
    pair_h=max(sum(e['h']+20 for e in topics),sum(e['h']+20 for e in quotes)+title_h)+86
    people_h=106+max(1,(len(report['people'])+1)//2)*76
    height=810+overview['h']+G+pair_h+G+people_h+160
    im=Image.new('RGB',(W,height),'#edf7fc')
    art=Path(__file__).with_name('daily_background.webp')
    if art.exists():
        src=Image.open(art).convert('RGB')
        scale=max(W/src.width,height/src.height)
        src=src.resize((round(src.width*scale),round(src.height*scale)),Image.Resampling.LANCZOS)
        # Fill the whole report once, without stretching or tiled seams.
        left=max(W-src.width,min(0,round(W/2-src.width*.60)))
        im.paste(src,(left,(height-src.height)//2))
    im=Image.blend(im,Image.new('RGB',im.size,'#ecf7fc'),.16)
    d=ImageDraw.Draw(im)
    def panel(x,y,w,h):
        glass=Image.new('RGBA',(int(w)+1,int(h)+1))
        gd=ImageDraw.Draw(glass)
        gd.rounded_rectangle((0,0,w,h),24,fill=(255,255,255,218),outline=(225,243,252,245),width=2)
        im.paste(glass,(int(x),int(y)),glass)
    panel(M,34,inner,210)
    d.text((M+30,55),'GREY  /  CHALDEA GROUP DAILY',font=fonts[23],fill=blue)
    d.text((M+28,94),'群聊日报',font=fonts[64],fill=ink)
    for i,line in enumerate(wrap(report['label'],inner-420,32)):
        d.text((M+350,116+i*42),line,font=fonts[32],fill=blue)
    stamp=datetime.fromtimestamp(report['at'],TZ).strftime('%Y.%m.%d  %H:%M')
    d.text((M+30,194),stamp+'  /  最近'+str(report['days'])+'天',font=fonts[23],fill=muted)
    def paint(e,x,y,w):
        panel(x,y,w,e['h']);d.rounded_rectangle((x+20,y+28,x+25,y+62),2,fill='#67c6e9');ty=y+25
        for line in e['title']:d.text((x+34,ty),line,font=fonts[28],fill=blue);ty+=50
        ty+=18
        for line in e['lines']:d.text((x+32,ty),line,font=fonts[e['size']],fill=ink);ty+=fonts[e['size']].size+15
    values=[(str(report['total']),'消息条数'),(str(report['participants']),'参与人数'),(str(report['average']),'平均字数'),(report['peak'],'活跃高峰')]
    metric_w=(inner-3*G)//4
    for i,(value,label) in enumerate(values):
        x=M+i*(metric_w+G);panel(x,272,metric_w,145)
        d.text((x+26,290),value,font=fonts[48],fill=blue);d.text((x+28,360),label,font=fonts[25],fill=muted)
    start=max(report['at']-report['days']*86400,report['started'] or report['at'])
    scope=datetime.fromtimestamp(start,TZ).strftime('%m-%d %H:%M')+' — '+datetime.fromtimestamp(report['at'],TZ).strftime('%m-%d %H:%M')
    coverage=f'实际采集 {scope}  ·  普通聊天 {report["ordinary"]} 条  ·  内容分析 {analysis.get("sampled",0)}/{report["total"]} 条'
    panel(M,427,inner,98)
    d.text((M+24,446),coverage,font=fonts[23],fill=muted)
    hint='仅统计开启采集后收到的消息，不回填历史；话题随真实讨论生成。'
    if not report['ordinary']:hint='尚未收到普通聊天，仅收到 @ 消息，当前不能视为全群统计。'
    d.text((M+24,485),hint,font=fonts[23],fill=muted)
    panel(M,540,inner,238);d.text((M+30,560),'24 小时活跃度',font=fonts[28],fill=ink)
    d.text((W-M-230,568),'BEIJING TIME',font=fonts[20],fill=muted)
    maximum=max(report['hours']) or 1;step=(inner-64)/24
    for i,count in enumerate(report['hours']):
        x=M+32+i*step;bar=max(3,122*count/maximum)
        d.rounded_rectangle((int(x),int(736-bar),int(x+step-12),736),5,fill='#70c9ec')
        d.text((int(x),743),f'{i:02}',font=fonts[20],fill=muted)
    y=810;paint(overview,M,y,inner);y+=overview['h']+G
    panel(M,y,inner,72)
    d.text((M+24,y+14),'02  热门话题',font=fonts[38],fill=ink)
    d.text((M+col+G+4,y+14),'03  群聊金句',font=fonts[38],fill=ink)
    for items,x in [(topics,M),(quotes,M+col+G)]:
        sy=y+86
        for e in items:paint(e,x,sy,col);sy+=e['h']+20
    if honors:
        x=M+col+G;hy=y+86+sum(e['h']+20 for e in quotes)
        panel(x,hy,col,68);d.text((x+24,hy+12),'04  群友称号',font=fonts[32],fill=ink);hy+=84
        for h in honors:
            panel(x,hy,col,h['h']);ty=hy+22
            badge_y=ty
            for line in h['name']:d.text((x+28,ty),line,font=fonts[28],fill=ink);ty+=50
            for line in h['badge']:
                bw=fonts[25].getlength(line)+30
                bx=x+col-28-bw if h['inline'] else x+27
                by=badge_y if h['inline'] else ty
                d.rounded_rectangle((bx,by,bx+bw,by+40),19,fill='#dff3fc')
                d.text((bx+15,by+2),line,font=fonts[25],fill=blue)
                if not h['inline']:ty+=44
            ty+=18
            for line in h['lines']:d.text((x+30,ty),line,font=fonts[23],fill=muted);ty+=fonts[23].size+14
            hy+=h['h']+16
    y+=pair_h+G;panel(M,y,inner,people_h);d.text((M+30,y+24),('05' if honors else '04')+'  活跃成员',font=fonts[32],fill=ink)
    for i,p in enumerate(report['people']):
        x=M+30+(i%2)*(col+G);ty=y+94+(i//2)*76
        d.text((x,ty),f'{i+1:02}',font=fonts[28],fill=blue)
        names=wrap(p['name'],col-210,25);name=names[0]+('…' if len(names)>1 else '')
        d.text((x+58,ty),name,font=fonts[25],fill=ink);d.text((x+col-155,ty),f'{p["count"]} 条',font=fonts[25],fill=muted)
    y+=people_h+30;panel(M,y,inner,104);d.text((M+24,y+12),'青石出品！~必是精品',font=fonts[25],fill=blue)
    d.text((M+24,y+58),'脚本统计 · AI 内容分析 · 原始消息保留 7 天',font=fonts[20],fill=muted)
    im.save(path,optimize=True)
    return {'width':W,'height':height}
