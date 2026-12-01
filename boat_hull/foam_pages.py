"""A4 at physical scale: a model mm is one page mm unless a view is marked 축소."""
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Polygon, Rectangle
import numpy as np

from foam_model import (OUT, ANGLE, RAD, CELL, L, W, R, PIVOT, PROP_X, PROP_Z,
                        SHEET_G, GLUE_LOSS, gear, axis_z, at)

plt.rcParams.update({"font.family":"Malgun Gothic","pdf.fonttype":42,"axes.unicode_minus":False})
INK="#1d393f"; TEAL="#176d70"; MARK="#416c71"; LIGHT="#d5eae5"; RUST="#ad502d"; GOLD="#e6b56b"
DASH=(0,(3,2))


def page(title,n,series,sub=""):
    fig=plt.figure(figsize=(297/25.4,210/25.4),facecolor="white")
    ax=fig.add_axes([0,0,1,1])
    ax.set(xlim=(0,297),ylim=(0,210),aspect="equal")
    ax.set_autoscale_on(False);ax.axis("off")
    ax.text(10,198,title,fontsize=19,weight="bold",color=INK,va="center")
    ax.text(10,187,sub,fontsize=9,color=TEAL,va="center")
    ax.plot([10,287],[181,181],color="#b8cdca",lw=.65)
    ax.text(10,6,"아틀란티스   /   "+series,fontsize=7,color=MARK,va="center")
    ax.text(287,6,str(n),fontsize=8,color=MARK,ha="right",va="center")
    return fig,ax


def label(ax,x,y,s,size=9,color=INK,**kw):
    ax.text(x,y,s,fontsize=size,color=color,va=kw.pop("va","center"),**kw)


def note(ax,x,y,title,body):
    label(ax,x,y,title,12,TEAL,weight="bold",va="top")
    label(ax,x,y-8,body,9.6,va="top",linespacing=1.5)


def drawpoly(ax,pts,fill="white",edge=INK,lw=.9):
    ax.add_patch(Polygon(pts,closed=True,facecolor=fill,edgecolor=edge,lw=lw))


def keep(pdf,fig):
    pdf.savefig(fig)
    plt.close(fig)


def pack(ps,width,height):
    # Place the bounding boxes with a 3 mm gutter; every instance is present once.
    items=sorted([(p,i) for p in ps for i in range(len(p.origins))],
                 key=lambda k: -math.prod(k[0].size))
    pages=[]
    for p,i in items:
        choices=[]
        for j,(spaces,placed) in enumerate(pages):
            for k,(x,y,a,b) in enumerate(spaces):
                for turn,(w,h) in enumerate((p.size,p.size[::-1])):
                    if w<=a and h<=b:
                        choices.append((j,min(a-w,b-h),a*b-w*h,k,turn,w,h))
        if not choices:
            pages.append(([(0,0,width,height)],[]))
            j=len(pages)-1;k=0
            turn=0 if p.size[0]<=width and p.size[1]<=height else 1
            w,h=p.size[::-1] if turn else p.size
            assert w<=width and h<=height,(p.key,p.size)
        else:
            j,_,_,k,turn,w,h=min(choices)
        spaces,placed=pages[j]
        x,y,a,b=spaces.pop(k)
        placed.append((p,i,x,y,bool(turn)))
        # Cut the longer remaining strip in one piece, leaving usable stock.
        if a-w>b-h:
            new=[(x+w+3,y,a-w-3,b),(x,y+h+3,w,b-h-3)]
        else:
            new=[(x+w+3,y,a-w-3,h),(x,y+h+3,a,b-h-3)]
        spaces.extend(r for r in new if min(r[2:])>0)
    result=[items for _,items in pages]
    for sheet in result:
        boxes=[]
        for p,i,x,y,turn in sheet:
            w,h=p.size[::-1] if turn else p.size
            assert 0<=x<=width-w+.01 and 0<=y<=height-h+.01
            assert all(x+w<=a or a+c<=x or y+h<=b or b+d<=y for a,b,c,d in boxes)
            boxes.append((x,y,w,h))
    assert sum(map(len,result))==sum(len(p.origins) for p in ps)
    return result


def part_view(ax,p,i,x,y,turn=False,scale=1,stock=False):
    w,h=p.size
    def point(u,v):
        a,b=(h-v,u) if turn else (u,v)
        return x+scale*a,y+scale*b
    def text(u,v,s,size=7,**kw):
        label(ax,*point(u,v),s,size,rotation=90 if turn else 0,
              ha=kw.pop("ha","center"),**kw)
    drawpoly(ax,[point(*v) for v in p.shape],"#edf6f1" if stock else "white",
             lw=.45 if stock else .9)
    if stock:
        text(w/2,h/2,p.key,6)
        return
    for hole in p.holes:
        drawpoly(ax,[point(*v) for v in hole],"#e4ebeb",lw=.8)
    for x0,y0,x1,y1 in p.marks:
        a,b=point(x0,y0),point(x1,y1)
        ax.plot([a[0],b[0]],[a[1],b[1]],ls=DASH,lw=.6,c=MARK)
    anchors={"F":(10,17),"G":(10,13),"H":(8,24),"J":(8,24),"Y":(38,12),
             "Z":(15,17),"E":(41,135),"T":(101,70),"P":(60,30),"W":(18,16),"L":(80,118)}
    tx,ty=anchors.get(p.key,(w/2,h/2))
    short=min(w,h)<22 or w<55 or p.key in ("F","G","H","J","Z","Y")
    text(tx,ty,f"{p.key}·{i+1}" if short else f"{p.key}·{i+1}   {p.name}",7.5 if short else 10,weight="bold")
    if p.key=="B":
        for station in (16,219):
            for z in range(10,46,5):
                u0,v0=point(station,z-5);u1,v1=point(station+5,z-5)
                ax.plot([u0,u1],[v0,v1],lw=.6,c=TEAL)
                if z%10==0: text(station+7,z-5,str(z),5.5,ha="left",color=TEAL)
        text(30,47,"← 선미",7,color=TEAL)
    if p.key=="L":
        for v in range(160,186,5): text(v-78,34,str(v),6.0,color=TEAL)
        text(21,125,"← 선미",8,color=TEAL)
        text(64,52.5,"Q",6.5,color=TEAL)
        text(64,112.5,"Q",6.5,color=TEAL)
    if p.key=="T":
        for u,v,s in [(45,32,"빵판"),(40,94,"ESP32"),(110,108,"DRV8833")]:
            text(u,v,s,8,color=TEAL)
    if p.key=="E": text(57,82,"← 톱니축",7,color=TEAL)
    if p.key=="Y": text(64,12,"기본 암 본뜨기",5.2,color=TEAL)


def patterns(ps):
    sheets=pack(ps,277,166)
    stock=pack(ps,890,590)
    assert len(stock)==1,"All panels must fit a single 600 × 900 sheet"
    with PdfPages(OUT/"재단도안_A4_실물크기.pdf") as pdf:
        fig,ax=page("종이를 대고 자르는 실물 도안",1,"재단 도안","A4 가로   /   실제 크기 100%   /   전체 "+str(len(sheets)+2)+"쪽   /   자르는 종이는 3쪽부터 끝까지 각 1장")
        ax.add_patch(Rectangle((17,45),100,100,fill=False,edgecolor=INK,lw=.8))
        label(ax,67,94,"가로 100 mm\n세로 100 mm",14,TEAL,ha="center",linespacing=1.7)
        note(ax,135,166,"①  이 쪽만 먼저 인쇄","인쇄 창에서 ‘실제 크기’ 또는 100%를 선택해요.\n왼쪽 네모의 가로와 세로를 각각 자로 재세요.\n100 mm와 0.5 mm 이내로 맞으면 나머지를 뽑아요.")
        note(ax,135,117,"②  3쪽부터 실선을 따라 자르기","같은 글자라도 A·1과 A·2는 서로 다른 조각이에요.\n모든 페이지를 한 번씩 뽑으면 필요한 수량이 맞아요.\n회색 구멍은 도려내고 점선과 숫자는 보드에 옮겨요.")
        note(ax,135,68,"③  종이와 보드에 같은 번호 쓰기","잘라 낸 종이를 5 mm 보드에 대고 따라 그려요.\n칼날을 수직으로 세우고 자를 대어 여러 번 잘라요.\n방향타 Y의 기본 암 자리는 실물을 대고 얕게 파요.")
        ax.plot([17,29],[28,28],c=INK,lw=.9)
        label(ax,32,28,"자르기",9)
        ax.plot([61,73],[28,28],c=MARK,ls=DASH,lw=.8)
        label(ax,76,28,"붙일 자리·눈금",9)
        ax.add_patch(Rectangle((132,26),9,4,facecolor="#e4ebeb",edgecolor=INK,lw=.7))
        label(ax,144,28,"회색 안쪽 도려내기",9)
        keep(pdf,fig)
        fig,ax=page("원판 한 장에 조각 놓기",2,"재단 도안","600 × 900 × 5 mm 한 장   /   이 페이지는 축소 배치도예요. 자를 때는 다음 쪽 실물 도안을 사용하세요.")
        scale=.248;ox,oy=12,22
        ax.add_patch(Rectangle((ox,oy),900*scale,600*scale,facecolor="#faf9ef",edgecolor=INK,lw=1))
        for p,i,x,y,r in stock[0]: part_view(ax,p,i,ox+(5+x)*scale,oy+(5+y)*scale,r,scale,True)
        label(ax,242,148,"원판 가로\n900 mm",11,TEAL)
        label(ax,242,120,"원판 세로\n600 mm",11,TEAL)
        label(ax,242,87,"테두리 여유\n5 mm",10)
        label(ax,242,61,"조각 사이\n3 mm 이상",10)
        keep(pdf,fig)
        for n,sheet in enumerate(sheets,3):
            counts="   ".join(p.key+"·"+str(i+1) for p,i,*_ in sheet)
            fig,ax=page("실물 재단   /   "+str(n-2),n,"실제 크기 100%","포함된 조각   "+counts)
            for p,i,x,y,turn in sheet: part_view(ax,p,i,10+x,12+y,turn)
            keep(pdf,fig)


def render_shapes(solids,eye=(-.85,-1.3,1.05)):
    # Depth-buffered assembly pictures retain small overlaps between the paper panels.
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    win=vtk.vtkRenderWindow();win.SetOffScreenRendering(1);win.SetSize(1050,680)
    ren=vtk.vtkRenderer();ren.SetBackground(1,1,1);win.AddRenderer(ren)
    for solid,color in solids:
        mapper=vtk.vtkPolyDataMapper()
        mapper.SetInputData(solid.toVtkPolyData(.12,.18,True))
        actor=vtk.vtkActor();actor.SetMapper(mapper)
        rgb=tuple(int(color[i:i+2],16)/255 for i in (1,3,5))
        prop=actor.GetProperty();prop.SetColor(*rgb);prop.SetAmbient(.42);prop.SetDiffuse(.67)
        prop.EdgeVisibilityOn();prop.SetEdgeColor(*[v*.78 for v in rgb])
        ren.AddActor(actor)
    cam=ren.GetActiveCamera();cam.SetPosition(*eye);cam.SetFocalPoint(0,0,0);cam.SetViewUp(0,0,1)
    cam.ParallelProjectionOn();ren.ResetCamera();cam.Zoom(1.09)
    ren.ResetCameraClippingRange();win.Render()
    cap=vtk.vtkWindowToImageFilter();cap.SetInput(win);cap.Update()
    im=cap.GetOutput();a=vtk_to_numpy(im.GetPointData().GetScalars())
    pixels=a.reshape(680,1050,-1)[::-1,:,:3].copy();win.Finalize()
    return pixels


def picture(fig,solids,box,eye=(-.85,-1.3,1.05)):
    ax=fig.add_axes([box[0]/297,box[1]/210,box[2]/297,box[3]/210])
    ax.imshow(render_shapes(solids,eye));ax.axis("off")


def guide(ps,d,gap):
    pp={p.key:p for p in ps}
    g=gear(d["bx"])
    def boards(keys,col="#b8dacf",dz=0):
        return [(s.translate((0,0,dz)) if dz else s,col) for k in keys for s in pp[k].solids]
    def items(keys,col):
        return [(g[k],col) for k in keys.split()]
    drive=items("motor motor_shaft shaft","#aab5b8")+items("cap","#e4d9c1")+items("sleeve coupler","#d2a653")+items("prop","#8baabe")
    servo=items("servo ears","#536676")+items("horn","#c1ae8f")
    with PdfPages(OUT/"그림_조립안내.pdf") as pdf:
        fig,ax=page("오늘 만드는 폼보드 보트",1,"조립 안내","선미는 프로펠러가 달린 뒤쪽, 선수는 뱃머리예요. 치수는 mm, 무게는 g입니다.")
        picture(fig,boards("ABCDEKLMNPQVWX")+boards("U","#bfdbd9",25)+boards("YZ","#c77c52")+drive+servo+
                boards("ST","#7fa1a4")+items("bread","#eddfbe")+items("esp driver","#609286"),
                (8,50,160,120))
        note(ax,174,169,"이 순서로 만들어요","①  양쪽 부력통을 붙여 물이 새는지 확인\n②  받침과 다리판을 붙이고 축·조향 맞춤\n③  전자실을 올리고 같은 무게의 추로 시험\n④  실제 장치를 연결해서 짧게 주행")
        note(ax,174,110,"책상 위에 꺼내 놓기","5 mm 폼보드 한 장, 종이 도안, 자와 칼·칼판,\n글루건, 절연테이프, 펜. 모터·샤프트 키트,\n서보 기본 암과 중앙 나사, 전원·전자부품.\n물시험에는 저울, 추, 휴지, 회수줄을 준비해요.")
        label(ax,13,46,"도안 번호 찾기",12,TEAL,weight="bold")
        label(ax,13,32,"A–D  좌우 부력통       E  서보 다리판       F·G  고정관 받침       H·J  모터 받침       K·L  앞 갑판",10)
        label(ax,13,20,"M·N·P·U  전자실 벽과 덮개       Q  배터리 가이드       S·T  전자 선반       V·W·X  서보 덮개       Y·Z  방향타",10)
        keep(pdf,fig)

        fig,ax=page("01   물이 들어가지 않는 네 칸 만들기",2,"조립 안내","부력통 하나를 먼저 만든 뒤 같은 방법으로 하나 더 만드세요. 칼과 뜨거운 글루는 어른과 함께 다뤄요.")
        picked=[s for k in "ABC" for s in pp[k].solids if s.Center().y<0]
        picture(fig,[(s,"#a4cbbf") for s in picked]+[(pp["D"].solids[0].translate((0,0,25)),"#e3c490")],(8,59,147,109))
        note(ax,158,169,"①  A 위에 B 두 장을 세워요","긴 벽 B는 바닥 A의 양쪽 긴 모서리에 올려요.\n그 사이의 빈 폭이 35 mm인지 자로 확인해요.")
        note(ax,158,132,"②  C 세 장을 긴 벽 사이에 붙여요","끝벽 바깥면은 바닥 양 끝과 맞춰요. 가운데 C는\n선미에서 117.5~122.5 mm인 점선 사이에 놓아요.")
        note(ax,158,94,"③  D로 덮고 네 변을 밀봉해요","가운데 C 윗면도 끊김 없이 접착해요. 완성 높이는\n65 mm예요. 잘린 단면·물에 닿는 종이 면 전체를\n절연테이프로 감싸고 이음부를 겹쳐 눌러 주세요.")
        note(ax,13,52,"④  자투리와 빈 부력통부터 물에 넣어요","자투리에 글루와 테이프를 붙여 30분 적셔 보세요. 접착이 풀리거나 종이가 젖으면 보수한 뒤 다시 시험해요.\n빈 통은 물기를 닦고 시험 전후 무게를 비교해요. 표면이 마른 뒤에도 무게가 늘거나 안에서 물소리가 나면 새는 곳을 찾아요.")
        keep(pdf,fig)

        fig,ax=page("02   두 통을 평행하게 놓고 받침 붙이기",3,"조립 안내","선미 끝이 x=0이에요. 받침의 오목한 곳은 위로 향해요. 먼저 테이프로만 잡고 다음 쪽의 실물 축과 대조한 뒤 접착하세요.")
        sub=fig.add_axes([.045,.37,.52,.46]);sub.set_aspect("equal");sub.axis("off")
        for y in (-82.5,37.5):sub.add_patch(Rectangle((0,y),240,45,facecolor=LIGHT,edgecolor=TEAL))
        for k,x,c in [("F",0,TEAL),("G",15,TEAL),("H",76,RUST),("J",89,RUST)]:
            sub.add_patch(Rectangle((x,-37.5),5,75,facecolor=c))
            sub.text(x+2.5,48 if k in "FH" else -54,k,ha="center",fontsize=11,color=INK)
        sub.plot([0,240],[0,0],ls="--",c=MARK,lw=.8)
        sub.text(120,6,"중앙 통로 75 mm",fontsize=10)
        sub.text(0,-98,"선미",fontsize=10);sub.text(209,-98,"뱃머리",fontsize=10)
        sub.set(xlim=(-10,251),ylim=(-109,91))
        note(ax,172,169,"①  두 통 사이를 75 mm로 맞춰요","앞과 뒤를 모두 재세요. E를 선미에 올리면\n양쪽 끝이 전체 폭 165 mm와 일치해요.")
        note(ax,172,128,"②  고정관 받침 F·G를 붙여요","각 받침의 뒤쪽 면은 x=0, 15 mm. 양 끝 귀의\n윗면은 바닥에서 37 mm예요. 옆벽 B에 찍은\n짧은 점선을 맞추고 양쪽 끝을 붙여요.")
        note(ax,172,80,"③  모터 받침 H·J를 붙여요","뒤쪽 면은 x=76, 89 mm, 귀의 윗면은 z=65.\n홈이 낮은 H가 선미 쪽이에요. 받침과 안쪽\n옆벽 이음을 테이프로 덧대세요.")
        note(ax,13,54,"④  E와 K로 갑판 자리 잡기","E를 선미에서 앞쪽으로 78 mm까지 두 통 위에 붙여요. 각 통의 뱃머리 쪽에는 K 두 장씩 겹쳐 붙여요.\nK는 x=78~240 mm, 각 부력통 위 중앙에 놓아요. 양쪽 K의 윗면 높이는 바닥에서 75 mm예요.")
        keep(pdf,fig)

        fig,ax=page("03   종이 위에 실제 축과 모터 올려 보기",4,"조립 안내","아래 옆면도는 A4 가로 100%에서 1:1입니다. 고정관과 커플러의 길이·지름은 실제 구매한 키트가 기준이에요.")
        ox,oz=57,80
        def sidepoly(points,col):
            drawpoly(ax,[(ox+x,oz+z) for x,z in points],col,lw=.8)
        def axial(u,r,length,col):
            arr=[]
            for a,v in ((u,-r),(u+length,-r),(u+length,r),(u,r)):
                x,z=at(a);arr.append((x-v*math.sin(RAD),z+v*math.cos(RAD)))
            sidepoly(arr,col)
        ax.plot([ox-40,ox+104],[oz,oz],ls=":",color=MARK);label(ax,ox+99,oz-4,"바닥 0",7)
        ax.plot([ox-45,ox+105],[oz+d["draft"]]*2,ls="--",color="#387aa8")
        label(ax,ox+96,oz+d["draft"]+4,"예상 수면",7,"#387aa8")
        axial(0,1.5,100,"#8b979e");axial(-2,18,4,"#afc9d5");axial(34.7,3,25,"#dac294")
        axial(94,4.5,22,GOLD);axial(109,1,8,"#a0a8a9");axial(117,9,22,"#a9b3b5")
        axial(139,8.5,5,"#eee3cc");axial(144,3.5,2,"#b9895e")
        for key,x,h in [("F",0,3),("G",15,3),("H",76,9),("J",89,9)]:
            zz=axis_z(x)-h/math.cos(RAD)
            sidepoly([(x,zz-4),(x+5,zz-4),(x+5,zz),(x,zz)],"#86b8ad")
            label(ax,ox+x+2,oz+zz-8,key,8,TEAL,ha="center")
        label(ax,16,oz-26,"프로펠러 회전 범위",8)
        label(ax,ox+4,oz+23,"고정관",8)
        label(ax,ox+50,oz+48,"커플러",8)
        label(ax,ox+85,oz+72,"흰 뒷마개 →",8)
        ax.plot([17,67],[35,35],c=INK,lw=1)
        for xx in range(17,68,10): ax.plot([xx,xx],[33,37],c=INK,lw=.7)
        label(ax,17,26,"50 mm 실물 확인선    /    28° 기울기",9)
        note(ax,176,169,"①  금속 부품만 먼저 맞춰 봐요","왼쪽이 프로펠러, 오른쪽이 모터 단자예요.\n축 100 mm · 프로펠러 Ø36 mm · 고정관 25 mm를\n가정했어요. 커플러 양쪽 고정나사를 확인해요.")
        note(ax,176,118,"②  움직이지 않는 부분만 묶어요","고정관을 F·G 홈에 얹어 좁은 테이프로 감고,\n모터 몸통은 H·J 받침에 감아 고정해요. 홈은\n실물에 대고 조금씩 넓혀요. 회전축은 자유롭게 둬요.")
        note(ax,176,65,"③  손으로 돌려 확인해요","전원을 끄고 손으로 돌렸을 때 걸림이나 휨이\n없어야 해요. 키트 스토퍼를 조이고, 모터 단자는\n절연해요. 축이 통과하는 구멍은 부력통에 없어요.")
        keep(pdf,fig)

        fig,ax=page("04   서보 기본 암에 방향타 바로 달기",5,"조립 안내","서보의 톱니축은 아래쪽, 축이 있는 끝은 선미 쪽입니다. 조향 연결봉 없이 Y와 Z가 함께 돌아요.")
        picture(fig,boards("E","#a9c7bd")+servo+boards("Y","#cd8d62",-8)+boards("Z","#b87754",-18),
                (8,61,146,113),eye=(-.48,-1,.48))
        note(ax,157,168,"①  기본 암을 빼고 서보를 위에서 넣어요","서보 귀가 E 윗면에 닿게 놓아요. E의 작은 구멍\n두 쌍으로 테이프 띠를 통과시켜 몸통을 고정해요.")
        note(ax,157,130,"②  서보를 중앙으로 맞춰요","프로펠러를 빼고 서보만 중앙(1500 µs)에 맞춘 뒤\n전원을 꺼요. 기본 암이 앞뒤로 향하게 끼워요.")
        note(ax,157,92,"③  실물 암을 Y 위에 본떠요","중심 나사를 Y의 사각 구멍에 맞추고 암 윤곽을 그려요.\n종이 한 겹부터 얕게 파서 암이 헛돌지 않게 끼워요.\n끝을 테이프로 감고 중심 나사는 아래에서 조여요.")
        note(ax,13,52,"④  Z 두 장을 겹쳐 Y에 꽂아요","Z의 넓은 날개 두 장을 겹쳐 붙이고 위의 작은 돌기를 Y 끝 구멍에 아래에서 끼워 접착해요. 날개와 단면을 테이프로 감싸요.\nV 두 장, W 두 장과 X를 상자처럼 붙여 서보 덮개를 만들고 E에 테이프로 고정해요. W의 홈으로 서보 선을 빼요.")
        keep(pdf,fig)

        fig,ax=page("05   배터리는 아래, 빵판은 위에 놓기",6,"조립 안내","왼쪽 그림은 위에서 본 배치입니다. 두 그림 모두 왼쪽이 선미입니다.")
        def tray(bounds,upper):
            sub=fig.add_axes(bounds);sub.set_aspect("equal");sub.axis("off")
            sub.add_patch(Rectangle((78,-72.5),167,145,facecolor="#e9f1ed",edgecolor=TEAL))
            def block(x,y,w,h,col,title):
                sub.add_patch(Rectangle((x,y),w,h,facecolor=col,edgecolor=INK,lw=.7))
                sub.text(x+w/2,y+h/2,title,ha="center",va="center",fontsize=8)
            if upper:
                block(89,-58,84,54,GOLD,"빵판 + IMU");block(97,13,55,28,LIGHT,"ESP32")
                block(184,33,22,22,"#bcca99","DRV");block(152,20,24,14,"#d3dadd","USB")
            else:
                b=d["bx"];block(b-49.9,-24.1,99.8,48.2,GOLD,"셀 2개 + 전원 모듈")
                block(b-73.4,-7,23.5,14,"#d3dadd","USB")
                for y in (-34,26):block(110,y,126,8,"#7aada6","")
                sub.plot([b,b],[-47,45],ls="--",lw=.8,color=RUST)
                sub.text(b,-52,f"{b:.1f} mm",ha="center",fontsize=8,color=RUST)
            sub.set(xlim=(74,249),ylim=(-78,77))
        tray([.025,.45,.285,.36],False);tray([.307,.45,.285,.36],True)
        label(ax,49,89,"아래층 L · Q",10,TEAL,ha="center");label(ax,132,89,"위층 T",10,TEAL,ha="center")
        note(ax,177,169,"①  L 위에 벽과 가이드를 붙여요","L은 K 위에 놓아요. M 두 장은 양쪽 긴 변에서\n10 mm 안쪽 점선에 붙여요. P는 L의 뒤쪽 끝 위,\nN은 L 앞쪽 단면 바깥으로 5 mm 튀어나와요.")
        note(ax,177,115,"②  배터리 중심을 눈금에 맞춰요",f"Q 두 개 안쪽 간격은 52 mm예요. 배터리 긴 변을\n앞뒤로 눕히고 USB가 선미를 보게 놓아요. 시작은\n선미에서 {d['bx']:.1f} mm. 테이프로 단단히 잡아요.")
        note(ax,13,73,"③  S 위에 선반 T를 올려요","M 안쪽에 S를 x=96~232 mm에 붙여 윗면을 바닥에서 115 mm로 맞춰요. T의 선미 끝은 x=84 mm예요.\n표시된 자리에 빵판·ESP32·DRV8833을 고정하고, MPU-9250은 빵판 j3~j12에 꽂아요. 동봉한 배선도의 W01~W29, C01을 따라요.")
        label(ax,13,27,"전선은 T의 홈과 P 윗홈을 지나게 한 뒤 P 홈을 테이프로 밀봉해요. 덮개 U는 네 모서리를 겹쳐 테이핑해서 다시 열 수 있게 해요.",9)
        keep(pdf,fig)

        fig,ax=page("06   저울과 수조로 확인하기",7,"조립 안내","예상값은 민물 정수면 기준입니다. 실제로 물에 넣기 전에는 수밀성과 주행 성능이 확인되지 않았어요.")
        note(ax,12,168,"①  실측 무게를 계산표에 넣어요",f"포장 없는 폼보드 한 장 {SHEET_G} g, 전원 모듈+셀 135 g을 임시로\n썼어요. 예상 폼 조각 {d['foam']:.1f} g, 완성 {d['mass']:.1f} g이에요. 실제\n원판은 L5, 부품별 무게는 D열에 입력하세요. L18이 새 배터리 자리예요.")
        note(ax,12,111,"②  전자제품 대신 같은 무게의 추를 놓아요","배터리·서보·모터·각 기판 자리에 무게를 나눠 고정해요.\n전자실에 마른 휴지를 놓고 덮개를 닫은 뒤 얕은 물에 띄워요.\n30분 뒤 휴지가 마르고 좌우 기울기 3° 이내, 전자실 하단까지\n25 mm 이상, 프로펠러 윗끝까지 물이 3 mm 이상이어야 해요.")
        note(ax,12,47,"③  통과하면 짧게 주행해요","말린 뒤 실제 부품을 넣고 프로펠러를 뺀 상태로 좌·중앙·우를 확인해요.\n전원을 끄고 프로펠러를 달아요. 회수줄을 다리판에 묶고 짧게 전진·정지·\n조향한 뒤 모터와 전자실을 열어 물기를 확인해요.")
        label(ax,178,166,"수평으로 띄운 시험 하중",13,TEAL,weight="bold")
        for yy,txt in [(151,"총무게       잠김       통 윗면 여유"),(138,"400 g        18.5 mm        46.5 mm"),
                       (125,"500 g        23.1 mm        41.9 mm"),(112,"600 g        27.8 mm        37.2 mm")]:
            label(ax,178,yy,txt,10)
        label(ax,178,96,f"설계 시작값   /   물높이 {d['draft']:.1f} mm",11,TEAL,weight="bold")
        label(ax,178,74,f"무게중심 x {d['cg'][0]:.1f} · y {d['cg'][1]:.1f} · z {d['cg'][2]:.1f} mm\n밀폐 공기 4 × {CELL:.2f} = {4*CELL:.2f} mL\n접착제 여유 {GLUE_LOSS} mL 차감 후 {d['air']:.1f} mL",9,linespacing=1.6)
        label(ax,178,42,"한쪽만 잠기면 먼저 좌우 짐을 옮겨요.\n선미가 더 잠기면 배터리를 뱃머리 쪽으로,\n뱃머리가 더 잠기면 선미 쪽으로 옮겨요.",9,linespacing=1.5)
        keep(pdf,fig)

        fig,ax=page("방향타가 닿지 않는지 위에서 비교하기",8,"조립 안내","파란색은 프로펠러가 도는 범위, 갈색은 방향타입니다. 전동 시험 전에 날개 고정과 빈 공간을 눈으로 확인하세요.")
        from matplotlib.transforms import Affine2D
        for i,deg in enumerate((-30,0,30)):
            sub=fig.add_axes([.035+i*.32,.40,.29,.40]);sub.set_aspect("equal");sub.axis("off")
            for y in (-82.5,37.5):
                sub.add_patch(Rectangle((0,y),59,45,facecolor=LIGHT,edgecolor=TEAL))
            sub.add_patch(Rectangle((PROP_X-10.5,-18),21,36,facecolor="#8fb6c8",alpha=.8))
            tr=Affine2D().rotate_deg_around(PIVOT,0,deg)+sub.transData
            sub.add_patch(Rectangle((-68,-6),97,12,transform=tr,facecolor="#d8ad8b"))
            sub.add_patch(Rectangle((-79,-5),30,10,transform=tr,facecolor=RUST))
            sub.plot(PIVOT,0,"o",ms=4,color=INK)
            sub.set(xlim=(-90,61),ylim=(-87,87));sub.set_title(f"{deg}°",fontsize=14,color=TEAL)
        note(ax,15,65,"처음에는 작은 각도부터 움직여요",f"도안 치수에서 ±30°를 2° 간격으로 돌려 계산한 프로펠러와의 최소 간격은 {gap:.1f} mm예요. 실물 키트와 손재단 오차가 달라요.\n서보가 계속 윙윙거리거나 팔이 기본 암에서 미끄러지면 멈춰서 고쳐요. 붙이는 순서와 회전 중심이 도안과 같은지도 확인해요.")
        keep(pdf,fig)

        fig,ax=page("수조 옆에서 기록하기",9,"조립 안내","선체에 이미 설치한 부품은 그대로 한 번만 세요. 뺀 부품만 같은 무게의 추로 대체합니다.")
        note(ax,13,167,"추를 한곳에 몰아 놓으면 균형이 달라져요","셀을 끼운 전원 모듈 자리에 135 g, 서보 자리에 55 g, 모터 자리에 18 g, 축 키트 자리에 22 g이 초기 추정값이에요.\n윗선반의 빵판과 센서 자리에 40 g, 두 작은 기판 자리에 합계 16 g, 배선 자리에 16 g을 나눠요. 잰 무게가 있으면 그 값을 쓰세요.")
        label(ax,13,125,"검사할 것",11,TEAL,weight="bold");label(ax,139,125,"처음 띄웠을 때",11,TEAL,weight="bold");label(ax,212,125,"30분 뒤",11,TEAL,weight="bold")
        for yy,txt in [(112,"선체와 추를 합친 무게 / 배터리 중심 눈금"),(98,"선미의 좌 · 우 물높이 (바닥부터 mm)"),
                (84,"뱃머리의 좌 · 우 물높이 (바닥부터 mm)"),(70,"수면 ~ 전자실 바닥 / 프로펠러 윗끝 잠김"),(56,"휴지 마름 / 회수 후 부력통 물소리")]:
            label(ax,13,yy,txt,10);ax.plot([139,204],[yy-2,yy-2],c=MARK,lw=.5);ax.plot([212,283],[yy-2,yy-2],c=MARK,lw=.5)
        label(ax,13,39,"같은 앞뒤 위치에서 양 바깥 벽 물높이 차가 약 8.6 mm면 3°예요. 테이프를 감은 뒤에도 B의 5 mm 눈금을 옮겨 그려 두세요.",9)
        label(ax,13,25,"침수 회수도 시험하려면 전원을 빼고 추와 회수줄을 단 채 전자실만 천천히 물로 채워요. 네 공기칸이 밀폐된 채 수면에 남는지 확인해요.",9)
        keep(pdf,fig)
