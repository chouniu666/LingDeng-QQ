"""In-memory local typesetting. No model, browser, network or filesystem writes."""
import base64
from datetime import date
from functools import lru_cache
from io import BytesIO
from pathlib import Path

ASSETS=Path(__file__).with_name("assets")


def render(report, fonts=None):
    from PIL import Image, ImageDraw, ImageFont
    fonts=fonts or (("/app/fonts/NotoSansCJK-Regular.ttc",2),("/app/fonts/NotoSerifCJK-Bold.ttc",2))

    @lru_cache(maxsize=25)
    def face(size,serif=False):
        path,index=fonts[int(serif)]
        return ImageFont.truetype(path,size,index=index)

    paper="#faf7ee"
    ink="#142e43"
    text="#394d58"
    rust="#a54628"
    navy,green=[("#102b43","#23716e"),("#123832","#196b55"),("#312342","#734c75")][report.edition]
    gold="#ffda92"
    pale="#cee1e9"
    canvas=Image.new("RGB",(1080,6700),paper)
    d=ImageDraw.Draw(canvas)
    with Image.open(ASSETS/f"night{report.edition}.png") as sky:
        canvas.paste(sky,(0,0))

    def label(x,y,s,size,fill=ink,bold=0,serif=False,anchor="lm",width=0):
        f=face(size,serif)
        if width and f.getlength(s)>width:
            while s and f.getlength(s+"…")>width:
                s=s[:-1]
            s+="…"
        d.text((x,y),s,font=f,fill=fill,stroke_width=bold,anchor=anchor)

    def nickname(x,y,value,size,width):
        # Simple round eyes and smiles are absent from several CJK font sets.
        if any(ch in value for ch in ("❍","⩊")):
            advance=sum(size if ch in "❍⩊" else face(size).getlength(ch) for ch in value)
            if advance<=width:
                for ch in value:
                    if ch=="❍":
                        r=size//3
                        x0=x+size//2
                        d.ellipse((x0-r,y-r,x0+r,y+r),outline=paper,width=3)
                        x+=size
                    elif ch=="⩊":
                        r=size//4
                        for off in (0,2*r):
                            d.arc((x+off,y-r//2,x+off+2*r,y+r*3//2),0,180,paper,3)
                        x+=size
                    else:
                        label(x,y,ch,size,paper)
                        x+=face(size).getlength(ch)
                return
        label(x,y,value,size,paper,width=width)

    def paragraph(x,y,value,width,size,lead,color=text,measure=False):
        f=face(size)
        line=""
        length=0
        for c in value:
            advance=f.getlength(c)
            if line and length+advance>width:
                if c in "，。！？、；：）》」】…":
                    carry=line[-1]
                    line=line[:-1]
                else:
                    carry=""
                if not measure:
                    label(x,y+lead//2,line,size,color)
                y+=lead
                line=carry
                length=f.getlength(carry)
            if c!=" " or line:
                line+=c
                length+=advance
        if line:
            if not measure:
                label(x,y+lead//2,line,size,color)
            y+=lead
        return y

    label(128,68,"灵灯 QQ   /   群 聊 日 报",30,"#ffefd2")
    label(51,173,"灵灯夜话",109,"#ffedc9",0,True)
    day=date.fromisoformat(report.day)
    label(57,288,day.strftime("%Y . %m . %d")+"   星期"+"一二三四五六日"[day.weekday()],33,gold,1)
    x=56
    size=76 if len(str(report.size))+len(str(report.total))<=6 else 54
    for v,u in ((report.size,"人发言"),(report.total,"条消息")):
        label(x,373,str(v),size,"#fff5dd",0,True)
        x+=int(face(size,True).getlength(str(v)))+16
        label(x,384,u,31,"#f1faff")
        x+=137
    y=559
    for i,(title,body) in enumerate(report.digest.topics):
        if not i:
            d.polygon([(62,y),(75,y-13),(88,y),(75,y+13)],rust)
            label(110,y,"今 日 头 条",31,rust,1)
            d.line((301,y,1019,y),"#d9c4a0",2)
            y+=69
            label(59,y,title,min(56,948//max(len(title),1)),ink,1,True,width=960)
            y+=52
        else:
            d.line((60,y,1020,y),"#dedace",2)
            y+=60
            label(60,y,f"{i+1:02}",39,green,0,True)
            label(135,y,title,41,ink,1,width=882)
            y+=39
        y=paragraph(60,y,body,960,37,58)+34

    for badge,value in (("群友金句",report.digest.quote),("精灵随笔",report.digest.note)):
        if not value:
            continue
        bg,fg=("#e5eee9",green) if badge=="群友金句" else ("#f5e8cf",rust)
        y0=y
        y=paragraph(218,y+20,value,771,35,52,ink,measure=True)+20
        y=max(y,y0+148)
        d.rounded_rectangle((60,y0,1020,y),radius=18,fill=bg)
        cy=(y+y0)//2
        d.rounded_rectangle((85,cy-52,189,cy+52),12,fg)
        label(137,cy-22,badge[:2],37,paper,0,True,"mm")
        label(137,cy+21,badge[2:],37,paper,0,True,"mm")
        paragraph(218,y0+20+(28 if y-y0==148 and face(35).getlength(value)<=771 else 0),value,771,35,52,ink)
        y+=20

    a=report.activity
    if report.peak:
        y+=41
        label(60,y,"群聊热度",42,ink,1)
        label(1020,y,report.peak,30,green,1,anchor="rm",width=746)
        y+=184
        peak=max(a.hours)
        for h,v in enumerate(a.hours):
            x=60+40*h
            if v:
                height=max(6,round(136*v/peak))
                d.rounded_rectangle((x,y-height,x+27,y),min(8,height//2),rust if v==peak else green)
            if h%4==0 or h==23:
                label(x+12,y+37,f"{h:02}",29,text,anchor="mm")
        d.line((60,y+3,1020,y+3),"#b9c7c4",2)
        y+=98

    if report.badges:
        width=978//len(report.badges)
        for i,(tag,alias,n) in enumerate(report.badges):
            x=60+i*width
            d.rounded_rectangle((x,y,x+width-18,y+146),18,"#f2ecdf")
            label(x+22,y+40,tag,31,rust,1)
            label(x+width-41,y+40,str(n)+(" 次" if tag=="破冰王" else " 条"),27,green,anchor="rm")
            label(x+22,y+99,alias,35,ink,width=width-60)
        y+=179

    d.rounded_rectangle((0,y,1080,6700),44,navy)
    y+=80
    label(60,y,"发言榜  ·  前十",52,gold,0,True)
    if report.size>=3:
        top=sum(row[2] for row in report.board[:3])
        label(1020,y+3,f"前三名共 {top} 条，占 {top/report.total:.1%}",31,pale,anchor="rm")
    y+=87
    for x,v in ((59,"排名"),(144,"群昵称"),(457,"QQ 尾号"),(962,"条数")):
        label(x,y,v,28,pale)
    y+=39
    for i,(alias,tail,n) in enumerate(report.board):
        d.line((60,y,1020,y),"#345168",2)
        cy=y+45
        color=("#ffd386","#d4eafa","#ffac79")[i] if i<3 else "#6bc9c0"
        if i<3:
            d.ellipse((64,cy-24,112,cy+24),color)
            d.ellipse((58,cy-30,118,cy+30),outline=color,width=2)
        label(88,cy,str(i+1),30,navy if i<3 else pale,1,False,"mm")
        nickname(144,cy,alias,36,297)
        label(461,cy,tail,30,pale)
        d.rounded_rectangle((600,cy-7,878,cy+7),7,"#39556b")
        length=max(5,int(278*n/report.board[0][2]))
        d.rounded_rectangle((600,cy-7,600+length,cy+7),min(7,length//2),color)
        label(1020,cy,str(n),39,color if i<3 else paper,1,False,"rm",133)
        y+=90
    d.line((60,y,1020,y),"#466073",2)
    label(540,y+54,report.scope,30,pale,anchor="mm",width=977)
    if y+120>canvas.height:
        raise ValueError("layout overflow")
    result=canvas.crop((0,0,1080,y+117))
    buf=BytesIO()
    result.save(buf,format="JPEG",quality=91,subsampling=0)
    if buf.tell()>1400000:
        buf=BytesIO()
        result.thumbnail((900,4900))
        result.save(buf,format="JPEG",quality=83)
    if buf.tell()>1400000:
        raise ValueError("oversize")
    return "base64://"+base64.b64encode(buf.getvalue()).decode("ascii")
