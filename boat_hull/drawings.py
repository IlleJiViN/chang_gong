"""Render the printable parts and purchased components in their assembly coordinates."""
from pathlib import Path
import vtk
from PIL import Image, ImageDraw, ImageFont
from boat import OUT, PIVOT

FIG = OUT.parent/"atlantis-figures"
COLORS = {"hull":"#47959b","deck":"#81b4b4","drive_hatch":"#b8dbda","electronics_hatch":"#bedbd6",
          "battery_plate":"#667d85","electronics_tray":"#879aa3","battery":"#f3ae49",
          "motor":"#a5a9ae","motor_cap":"#eee3c8","motor_tabs":"#ce954b","motor_shaft":"#adb5b5",
          "coupling":"#c89c47","shaft":"#778085","sleeve":"#ac8050","servo":"#384a65",
          "servo_ears":"#384a65","servo_horn":"#e3ded0","steering_hub":"#b9985e","rudder_arm":"#ca7955",
          "breadboard":"#e7dfc9","esp":"#315760","imu":"#4c9d8b","driver":"#74833e","prop":"#89999c"}

def preview(parts,gear,school):
    FIG.mkdir(exist_ok=True)
    scene=parts|gear
    mapper={}
    def view(name,items,eye=(-.78,-1.2,.94),size=(840,560)):
        win=vtk.vtkRenderWindow()
        win.SetOffScreenRendering(1)
        win.SetSize(*size)
        ren=vtk.vtkRenderer()
        win.AddRenderer(ren)
        ren.SetBackground(.98,.985,.98)
        for key,dz in items:
            solid=scene[key]
            if key not in mapper:
                m=vtk.vtkPolyDataMapper()
                m.SetInputData(solid.toVtkPolyData(.12,.16,True))
                mapper[key]=m
            actor=vtk.vtkActor()
            actor.SetMapper(mapper[key])
            actor.SetPosition(0,0,dz)
            col=COLORS.get(key,"#798d91").lstrip("#")
            actor.GetProperty().SetColor(*(int(col[i:i+2],16)/255 for i in (0,2,4)))
            actor.GetProperty().SetAmbient(.32)
            actor.GetProperty().SetDiffuse(.76)
            if key=="prop":
                actor.GetProperty().SetOpacity(.32)
            ren.AddActor(actor)
        cam=ren.GetActiveCamera()
        cam.SetPosition(*eye)
        cam.SetFocalPoint(0,0,0)
        cam.SetViewUp(*((0,0,1) if eye[2]<5 else (0,1,0)))
        cam.ParallelProjectionOn()
        ren.ResetCamera()
        cam.Zoom(1.12)
        ren.ResetCameraClippingRange()
        win.Render()
        cap=vtk.vtkWindowToImageFilter()
        cap.SetInput(win)
        cap.Update()
        w=vtk.vtkPNGWriter()
        w.SetInputConnection(cap.GetOutputPort())
        w.SetFileName(str(FIG/(name+".png")))
        w.Write()
        win.Finalize()
    def row(keys,z=0):
        return [(k,z) for k in keys.split()]
    drive=row("tube_insert motor motor_cap motor_tabs motor_shaft coupling shaft sleeve prop")
    steering=row("servo servo_ears servo_horn steering_hub rudder_arm")
    boards=row("breadboard esp imu driver")
    view("complete",row("hull deck drive_hatch electronics_hatch rudder_arm")+drive)
    view("inside",row("hull battery_plate battery")+drive+steering+row("electronics_tray",45)
         +[(k,45) for k,_ in boards],eye=(-.45,-1.3,1.6))
    view("bays",row("hull battery_plate battery")+drive+row("servo servo_ears"),eye=(0,-.05,7))
    view("steer",row("servo servo_ears servo_horn")+row("steering_hub",8)+row("drive_hatch",18)
         +row("rudder_arm",38),eye=(-.34,-1,.48))
    view("deck",row("deck")+row("drive_hatch electronics_hatch",27),eye=(-.4,-.85,1.2))
    scene.update(school)
    for k in ("aft_tub","fore_tub","upper_rim","hull","deck","drive_hatch","electronics_hatch",
              "battery_plate","electronics_tray","tube_insert","steering_hub","rudder_arm"):
        view("part_"+k,[(k,0)],size=(360,240))
    out=Image.new("RGB",(1400,520),"#fafbf9")
    draw=ImageDraw.Draw(out)
    font=ImageFont.truetype("malgun.ttf",23)
    for i,(file,title) in enumerate([("complete","뚜껑을 닫은 모습"),("inside","배터리 아래층과 전자 선반")]):
        pic=Image.open(FIG/(file+".png")).resize((700,467))
        out.paste(pic,(i*700,42))
        draw.text((24+i*700,10),title,font=font,fill="#28565c")
    out.save(OUT/"보트_3D보기.png")


def guide(summaries,slices):
    import math
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Rectangle, Polygon, Circle
    from matplotlib.transforms import Affine2D
    from boat import ANGLE, EXIT_Z, COMMON, SCHOOL, DRIVE, ELECTRONICS, OUTLINE
    plt.rcParams.update({"font.family":"Malgun Gothic","pdf.fonttype":42,"axes.unicode_minus":False})
    ink="#193e47"; teal="#1c7676"; orange="#b65436"
    def page(title,sub):
        fig=plt.figure(figsize=(297/25.4,210/25.4),facecolor="white")
        fig.text(.05,.94,title,fontsize=22,color=ink,weight="bold")
        fig.text(.052,.893,sub,fontsize=11,color=teal)
        return fig
    def pic(fig,key,bounds):
        ax=fig.add_axes(bounds)
        ax.imshow(plt.imread(FIG/(key+".png")))
        ax.axis("off")
    def line(fig,x,y,heading,body):
        fig.text(x,y,heading,fontsize=14,color=ink,weight="bold",va="top")
        fig.text(x,y-.05,body,fontsize=11,color="#273d42",va="top",linespacing=1.55)
    def finish(pdf,fig,i):
        fig.text(.05,.032,"아틀란티스    /    조립 설명서",fontsize=9,color=teal)
        fig.text(.93,.032,str(i),fontsize=9,color=teal)
        pdf.savefig(fig)
        plt.close(fig)
    names={"aft_tub":"01  뒤쪽 아래통","fore_tub":"02  앞쪽 아래통","upper_rim":"03  위 테두리",
        "hull":"01~03 대체  일체형 몸통","deck":"04  붙이는 갑판","drive_hatch":"05  조향 덮개",
        "electronics_hatch":"06  전자실 덮개","battery_plate":"07  배터리판","electronics_tray":"08  전자 선반",
        "tube_insert":"09  추진축 삽입부","steering_hub":"10  회전 허브","rudder_arm":"11  팔과 방향타 날개"}
    modes=summaries
    school=modes["school"]
    with PdfPages(OUT/"조립배치도.pdf") as pdf:
        for i,keys in enumerate([SCHOOL+["hull","deck","drive_hatch"],COMMON[2:]]):
            fig=page("학교에서 뽑을 부품" if i==0 else "배 안에 넣고 조립할 부품",
                     "학교 분할형은 01·02·03을 각 1개 출력하세요. 일체형 몸통은 이 세 개를 대신합니다." if i==0 else
                     "04~11은 선체 종류와 관계없이 각 1개. fit_coupon.stl 시험편도 1개 먼저 출력하세요.")
            for j,k in enumerate(keys):
                col=j%3; r=j//3; x=.045+col*.315; y=.49-r*.365
                pic(fig,"part_"+k,[x,y+.047,.285,.255])
                fig.text(x+.01,y+.055,names[k],fontsize=12,weight="bold",color=ink)
                mins=math.ceil(int(slices[k]["seconds"])/60)
                fig.text(x+.01,y+.018,f"{k}.stl    ·    {float(slices[k]['part_g']):.1f} g    ·    {mins//60}시간 {mins%60}분",fontsize=8.3)
            finish(pdf,fig,i+1)
        fig=page("01   아래통을 맞추고, 공기가 남을 세 칸을 찾으세요",
                 "위에서 본 모습입니다. 왼쪽이 프로펠러가 달릴 선미, 오른쪽이 뾰족한 뱃머리입니다.")
        ax=fig.add_axes([.06,.32,.52,.5])
        ax.set_aspect("equal"); ax.axis("off")
        ax.add_patch(Polygon(OUTLINE,facecolor="#e4eeec",edgecolor=ink,lw=2))
        for yy in (-75,18.5):
            ax.add_patch(Rectangle((0,yy),89.5,56.5,color="#9dcfc3"))
        ax.add_patch(Polygon([(184,-54.6),(225,-30),(225,30),(184,54.6)],facecolor="#9dcfc3"))
        for x,y,t in [(44,47,"밀폐 공기"),(44,-47,"밀폐 공기"),(203,0,"밀폐\n공기"),(45,0,"서보 · 모터"),(136,0,"배터리\n전자 선반")]:
            ax.text(x,y,t,ha="center",va="center",fontsize=11,color=ink)
        ax.axvline(89.5,ymin=.14,ymax=.86,color=ink,ls="--")
        ax.set(xlim=(-8,230),ylim=(-87,87))
        line(fig,.61,.80,"①  평평한 책상에 01과 02를 놓아요.","막힌 면 두 개가 가운데에서 만나요.\n03을 올려 네 모서리가 맞는지 보세요.")
        line(fig,.61,.61,"②  아래통과 03을 접착해요.","붙일 면을 닦고, PLA에 맞는 방수 접착제를\n얇고 끊김 없이 바르세요. 격벽 윗면도 붙여요.")
        line(fig,.61,.41,"③  초록색 칸을 비워 둬요.","전선은 가운데 구멍으로만 지나가요.\n초록색 칸에 구멍을 뚫으면 공기가 새요.")
        line(fig,.06,.23,"④  갑판 04를 접착하기 전에 부품을 맞춰 봐요.","다음 두 장을 보며 서보·모터·샤프트를 가조립하세요. 접착제는 제품에 적힌 시간만큼 굳히세요.")
        finish(pdf,fig,3)
        fig=page("02   모터의 은색 축을 배 뒤쪽으로 향하게 놓으세요",
                 "A4 가로 · 인쇄 배율 100% · 아래 50 mm 눈금을 자로 확인하면 옆면 그림이 실물 크기입니다.")
        # A 169 x 78 mm viewport with a matching model-space span makes the section 1:1.
        ax=fig.add_axes([12/297,85/210,169/297,78/210])
        ax.set(xlim=(-70,99),ylim=(-26,52),aspect="equal")
        ax.axis("off")
        a=Affine2D().rotate_deg(ANGLE).translate(0,EXIT_Z)+ax.transData
        def axial(u,z,w,h,c):
            ax.add_patch(Rectangle((u,z),w,h,transform=a,facecolor=c,edgecolor=ink,lw=.7))
        ax.add_patch(Rectangle((0,0),88,2,color="#72aaaa"))
        ax.plot([0,0],[-.1,52],color=teal,lw=1.5)
        ax.add_patch(Polygon([(55,2),(84,2),(84,21),(55,13)],facecolor="#9bbcb8",edgecolor=teal))
        axial(-62,-1.5,100,3,"#939e9e");axial(-60,-18,4,36,"#d0e4e5")
        axial(-13,-3,25,6,"#d5b992");axial(32,-4.5,25,9,"#d2a146")
        axial(53,-1,7,2,"#a4acac");axial(60,-9,22,18,"#a7b0b2");axial(82,-8.7,5,17.4,"#eee4cf")
        axial(86,-5,2,10,"#c48148")
        ax.plot([-63,84],[EXIT_Z-63*math.tan(math.radians(ANGLE)),EXIT_Z+84*math.tan(math.radians(ANGLE))],lw=.7,ls="--",c=ink)
        ax.text(-65,17,"프로펠러\n회전 범위",fontsize=8);ax.text(-19,22,"고정관",fontsize=8)
        ax.text(26,29,"커플러",fontsize=8);ax.text(54,43,"은색 몸통   흰 뒷마개",fontsize=8)
        ax.text(18,2.5,"14.5°",color=orange,fontsize=10)
        fig.text(.055,.35,"선미  ←",fontsize=12,color=teal)
        ax=fig.add_axes([15/297,46/210,55/297,12/210])
        ax.set(xlim=(0,55),ylim=(0,12));ax.axis("off");ax.plot([0,50],[6,6],color=ink)
        for x in range(0,51,10): ax.plot([x,x],[4,8],color=ink,lw=1)
        fig.text(.052,.184,"이 선의 양 끝은 50 mm",fontsize=10)
        line(fig,.63,.82,"①  시험편에 고정관을 끼워 봐요.","축·관·립실을 재고 맞는 09를 준비하세요.\n09 바깥은 선체에, 고정관 바깥은 09에 접착해요.")
        line(fig,.63,.62,"②  회전축을 연결해요.","선실 쪽에 맞는 립실과 그리스를 넣으세요.\n커플러 한쪽은 모터 축, 반대쪽은 긴 샤프트예요.")
        line(fig,.63,.42,"③  모터를 경사 받침에 묶어요.","받침의 두 슬롯에 밴드를 한 줄씩 통과시켜요.\n전원을 끄고 손으로 돌려 걸림이 없는지 보세요.")
        fig.text(.052,.09,"판매 사진 열기   |   모터 길이(축 포함) 35 mm, 몸통 한 방향 18 mm. 커플러·고정관·립실은 실물에서 재세요.",
                 fontsize=10,color=teal,url="https://www.devicemart.co.kr/data/collect_img/kind_0/goods/detail/1287094_1.jpg")
        finish(pdf,fig,4)
        fig=page("03   서보 위에 회전 허브와 방향타를 끼우세요",
                 "옆에서 본 분해 그림. 팔 끝의 세로 날개가 물에 들어갑니다. 긴 철사 연결봉은 필요하지 않습니다.")
        pic(fig,"steer",[.04,.25,.51,.58])
        for j,t in enumerate(["위에서부터   11 방향타 팔 → O링 → 05 덮개와 부싱","→ 10 회전 허브 → 서보 기본 암 → MG996R"]):
            fig.text(.065,.22-j*.048,t,fontsize=10,color=teal)
        line(fig,.57,.82,"①  서보를 네 기둥에 고정해요.","톱니축이 위를 보게 놓고 귀에 나사 4개를 끼워요.\n프로펠러를 뺀 상태로 서보를 중앙(1500 µs)에 맞춰요.")
        line(fig,.57,.62,"②  기본 암 위에 10을 고정해요.","양팔 기본 암을 선체 앞뒤로 놓고 중앙 나사를 조여요.\n10의 양쪽 구멍(중심에서 10 mm)을 짧은 나사로 고정해요.")
        line(fig,.57,.42,"③  부싱과 O링을 끼워요.","05 아래에서 부싱을 넣어 바깥면을 고정해요.\n05를 허브에 씌운 후 윗홈에 그리스를 바른 O링을 둬요.")
        line(fig,.57,.22,"④  11을 배 뒤쪽으로 꽂아요.","사각 끝에 끼우고 M3 나사와 와셔로 잡아요.\n중앙에서 날개가 프로펠러 바로 뒤에 오는지 봐요.")
        finish(pdf,fig,5)
        fig=page("04   아래층은 배터리, 위층은 빵판이에요",
                 "전원을 끄고 조립하세요. 방향 표시는 선미에서 뱃머리 방향입니다.")
        pic(fig,"bays",[.02,.49,.51,.37])
        ax=fig.add_axes([.07,.10,.40,.36])
        ax.set_aspect("equal");ax.axis("off")
        ax.add_patch(Rectangle((91,-52),87.5,104,facecolor="#dce6e4",edgecolor=ink))
        for x,y,w,h,color,label in [(93.5,-51,84,54.3,"#e8d8b3","400홀 빵판"),
                (94,23,54.4,27.9,"#b9d6d0","ESP32"),(154,5,22,22,"#c5d39b","DRV8833"),
                (105,-7,25,15,"#9dcabe","센서"),(148.4,31,24.6,12,"#d1d9dc","USB")]:
            ax.add_patch(Rectangle((x,y),w,h,facecolor=color,edgecolor=ink))
            ax.text(x+w/2,y+h/2,label,ha="center",va="center",fontsize=8,color=ink)
        ax.set(xlim=(81,191),ylim=(-58,57))
        ax.text(91,-57,"선미  ←",ha="left",va="top",fontsize=8,color=teal)
        ax.text(178,-57,"→  뱃머리",ha="right",va="top",fontsize=8,color=teal)
        line(fig,.56,.82,"①  배터리판 07을 바닥의 네 턱에 고정해요.","M2 나사 4개를 사용해요. 전원 모듈을 가로로 눕히고\n밴드 2개를 슬롯에 감아 앞뒤로 밀리지 않게 잡아요.")
        line(fig,.56,.63,"②  배터리 중심을 눈금에 맞춰요.",f"선미에서 학교형 {school['battery']:.1f} mm, 일체형 {modes['mono']['battery']:.1f} mm가 시작점이에요.\n07의 첫 눈금은 123 mm이고, 다음 눈금은 5 mm 간격이에요.")
        line(fig,.56,.44,"③  선반 08의 앞끝을 두 고정턱에 넣어요.","뒤쪽을 내려 M2 나사 2개로 고정해요. 빵판·ESP32·\nDRV8833을 각 턱에 대고 탈착식 절연 테이프로 붙여요.")
        line(fig,.56,.25,"④  번호가 같은 선을 연결해요.","MPU-9250 핀은 빵판 j3~j12에 꽂아요. 동봉한\n배선도에서 W01~W29와 USB 케이블 C01을 따라가요.")
        finish(pdf,fig,6)
        fig=page("05   갑판을 붙이고, 여닫는 뚜껑에 패킹을 넣으세요",
                 "04는 세 공기칸을 영구 밀폐합니다. 05와 06은 나사를 풀어 다시 열 수 있습니다.")
        pic(fig,"deck",[.02,.36,.52,.46])
        line(fig,.56,.81,"①  선체와 갑판 사이를 한 바퀴 밀봉해요.","04를 들어 외곽 벽, 세 공기칸을 둘러싼 모든 벽,\n격벽과 나사 기둥 윗면에 접착제를 끊김 없이 발라요.")
        line(fig,.56,.61,"②  구멍을 맞추고 평평하게 굳혀요.","점검구에 접착제가 번지지 않게 닦아요. 가운데 격벽의\n배선 구멍은 전선 한 가닥씩 사이까지 밀봉해요.")
        line(fig,.56,.41,"③  뚜껑 아랫면의 홈을 따라 패킹을 넣어요.","05에 나사 6개, 06에 12개. 마주 보는 쪽을 번갈아\n조여요. 나사가 막힌 구멍 바닥을 뚫지 않게 해요.")
        line(fig,.06,.24,"④  프로펠러를 빼고 방향타가 움직이는지 보세요.","서보를 가운데에서 좌우로 조금씩 움직여요. 날개와 선체가 닿거나 서보가 계속 윙윙거리면 멈추고 중심을 다시 맞춰요.")
        finish(pdf,fig,7)
        fig=page("06   물에 넣기 전에 무게를 재고 수면을 비교하세요",
                 "가장 먼저 얕은 수조에서 시험하세요. 전자제품 대신 같은 무게의 추를 같은 자리에 고정합니다.")
        ax=fig.add_axes([.055,.52,.53,.27]);ax.axis("off");ax.set_aspect("equal")
        ax.add_patch(Rectangle((0,0),225,75,facecolor="#eef4f2",edgecolor=ink))
        ax.plot([0,225],[school["stern"],school["bow"]],lw=2,c="#3987ad")
        ax.text(8,school["stern"]+3,"예상 수면",color="#236a94",fontsize=10)
        ax.text(4,-13,"선미",fontsize=10);ax.text(202,-13,"뱃머리",fontsize=10)
        ax.set(xlim=(-5,230),ylim=(-18,85))
        for j,k in enumerate(["school","mono"]):
            v=modes[k]
            fig.text(.06,.44-.09*j,f"{v['name']}   출력 {v['printed']:.1f} g   /   완성 {v['mass']:.1f} g\n"
                     f"선미 {v['stern']:.1f} mm  ·  선수 {v['bow']:.1f} mm  ·  밀폐 공기 {v['air']:.0f} mL",fontsize=11)
        line(fig,.60,.81,"①  저울값을 계산표에 적어요.","출력 지지대를 떼고 부품별로 재세요. 계산표 C열에\n입력하고, E5에 배터리 위치를 넣어요.")
        line(fig,.60,.60,"②  추와 마른 휴지를 넣고 30분 띄워요.","휴지가 마르고, 수면에서 점검구까지 25 mm 이상,\n좌우 기울기 3° 이하면 통과예요.")
        line(fig,.60,.39,"③  침수 시험으로 공기칸을 확인해요.","뱃머리 고리에 줄을 걸고 두 점검구를 열어 물을 채워요.\n추를 실은 채 떠서 회수 가능해야 해요.")
        line(fig,.06,.20,"④  배를 완전히 말린 다음 실제 부품을 넣어요.","앞 시험을 통과하면 프로펠러를 장착하고 짧게 움직여요. 다시 열어 추진축·조향축·전자실에 물이 들어왔는지 확인하세요.")
        finish(pdf,fig,8)
        fig=page("방향타 움직임을 위에서 확인하세요","세 그림 모두 위가 좌현, 왼쪽이 선미입니다. 원점은 서보 회전축이며 파란색은 프로펠러가 도는 구역입니다.")
        for i,angle in enumerate((-30,0,30)):
            ax=fig.add_axes([.03+i*.32,.37,.31,.40]);ax.axis("off");ax.set_aspect("equal")
            ax.add_patch(Rectangle((0,-73),54,146,facecolor="#deebe8",edgecolor=teal))
            ax.add_patch(Rectangle((-59,-18),7,36,color="#81b3c7"))
            transform=Affine2D().rotate_deg_around(PIVOT,0,angle)+ax.transData
            ax.add_patch(Rectangle((-77,-4),PIVOT+79,8,transform=transform,color="#c78562"))
            ax.add_patch(Rectangle((-94,-2),25,4,transform=transform,color="#843d29"))
            ax.add_patch(Circle((PIVOT,0),3,facecolor=ink)); ax.set(xlim=(-103,55),ylim=(-73,74))
            ax.set_title(("한쪽 30°","가운데 0°","반대쪽 30°")[i],fontsize=13,color=ink)
        fig.text(.07,.22,f"CAD에서 2°마다 검사한 최소 간격은 {school['gap']:.1f} mm입니다. 실제 서보 펄스와 각도의 관계는 조립 후 확인하세요.",fontsize=12)
        finish(pdf,fig,9)
        fig=page("조립 전에 꺼내 놓을 부품과 나사","아래는 출력물에 붙이는 실제 부품입니다. 공구 사용과 접착·탭 작업은 어른과 함께 진행하세요.")
        line(fig,.06,.81,"추진부   ·   그림 02","DC 모터 1개, 샤프트·프로펠러·커플러 키트 1세트,\n모터 고정 밴드 2개, 회전용 립실 1개, 방수 그리스.\n고정관 외경과 축 지름을 재고 09를 먼저 맞춰 보세요.")
        line(fig,.06,.55,"조향부   ·   그림 03","MG996R와 양팔 기본 암·중앙 나사, 귀 고정 나사 4개,\n허브용 짧은 M2급 2개, M3×8과 Ø12 이상 와셔 1세트.\n부싱 내경 12 / 외경 16 / 길이 8 mm, O링 12 × 1.5 mm.")
        line(fig,.06,.29,"배터리와 전자 선반   ·   그림 04","셀 2개와 전원 모듈, 빵판·ESP32·DRV8833·MPU-9250,\n접시머리 M2×6 6개, 밴드 2개, 테이프, 점퍼와 USB 케이블.")
        line(fig,.55,.81,"방수   ·   그림 05","M2.5×8 나사 18개, 약 1.9 × 1 mm 패킹, PLA와 물에\n맞는 접착제, 분할 이음 보강 테이프와 수지. 접착제가\n회전하는 축이나 부싱 안쪽에 묻지 않게 하세요.")
        line(fig,.55,.55,"기본 삽입부의 추진축 치수","고정관 Ø6 mm, 회전축 Ø3 mm, 립실 Ø8 × 폭 3 mm.\n키트 표기의 2 mm는 모터 연결 쪽입니다. 세 치수와\n립실 폭이 다르면 원본의 치수 설정을 바꿔 출력하세요.")
        line(fig,.55,.29,"물시험   ·   그림 06","주방저울, 자, 추, 회수줄, 마른 휴지와 얕은 수조.\n배를 건져서 뚜껑을 열고 휴지가 마른지 확인하세요.")
        finish(pdf,fig,10)
