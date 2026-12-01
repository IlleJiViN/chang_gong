"""Regenerate the paper cutting patterns, assembly guide and editable freshwater worksheet."""
import math
import shutil
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import xlsxwriter

from foam_model import (OUT, L, W, A, H, SPAN, IROLL, IPITCH, CELL, PROP_TOP, PROP_X,
                        BAT_MIN, BAT_MAX, SHEET_G, GLUE_LOSS, panels, masses, hydro, validate)


def workbook(ps):
    rows=masses(ps)
    mass,cg,*_=hydro(rows)
    target=rows[0][2]+(L/2-cg[0])*mass/rows[0][1]
    assert BAT_MIN<=target<=BAT_MAX
    bx=round(target,1)
    rows[0]=(rows[0][0],rows[0][1],bx,*rows[0][3:])
    mass,cg,draft,gm,gml,heel,trim=hydro(rows)
    slope=math.tan(math.radians(trim))
    roll=math.tan(math.radians(heel))
    stern,bow=draft-120*slope,draft+120*slope
    free=75-max(stern,bow)-SPAN/2*abs(roll)
    prop_depth=draft+(PROP_X-120)*slope-18*abs(roll)-PROP_TOP-11*abs(slope)
    air=4*CELL-GLUE_LOSS
    area=sum(p.area for p in ps)
    assert min(gm,gml)>0 and max(abs(heel),abs(trim))<=3 and free>=25 and prop_depth>=3
    assert air>=1.1*600
    wb=xlsxwriter.Workbook(OUT/"무게중심과_부력.xlsx")
    ws=wb.add_worksheet("폼보드 배")
    header=wb.add_format({"bg_color":"#1c5356","font_color":"white","bold":True,"text_wrap":True})
    field=wb.add_format({"bg_color":"#DDF3F3","num_format":"0.0","font_color":"#065c68"})
    num=wb.add_format({"num_format":"0.0"})
    answer=wb.add_format({"num_format":"0.0","bold":True,"font_color":"#126459"})
    warn=wb.add_format({"bg_color":"#ffe1c4","bold":True})
    ws.freeze_panes(4,1)
    for col,width in [("A:A",29),("B:B",7),("C:H",13),("I:I",30),("K:K",35),("L:L",16),("M:M",67)]:
        ws.set_column(col,width)
    ws.merge_range("A1:M1","아틀란티스   /   폼보드 시험선     ·     민물 1.00 g/mL, mm · g · mL",header)
    ws.merge_range("A2:I2","하늘색 칸에 실측값을 넣으세요. D열은 같은 번호 조각 전부의 무게입니다. 선미 x=0, 중심선 y=0, 바닥 z=0.")
    ws.write_row("A4",["탑재 항목","수량","예상 g","실측 합계 g","적용 g","앞뒤 x","좌우 y","높이 z","입력 기준"],header)
    ws.write_row("K4",["입력과 계산","값","설명"],header)
    def value(n,title,val,detail,formula=None,editable=False):
        ws.write(f"K{n}",title)
        if formula:
            ws.write_formula(f"L{n}",formula,answer,val)
        elif val is None:
            ws.write_blank(f"L{n}",None,field)
        else:
            ws.write_number(f"L{n}",val,field if editable else num)
        ws.write(f"M{n}",detail)
    value(5,"포장 벗긴 원판 한 장 g",SHEET_G,"600 × 900 × 5 mm 한 장을 재서 입력. 270 g은 임시값.",editable=True)
    value(6,"공기칸 안쪽 글루·테이프 부피 mL",GLUE_LOSS,"네 칸 합산 차감. 기본 25 mL는 설계 여유로 둔 추정값.",editable=True)
    value(7,"장착한 배터리 중심 x (선택)",None,"비워 두면 권장 위치 자동 적용. 레일 눈금을 실제로 읽었으면 입력.",editable=True)
    start=5
    end=len(rows)+4
    nfixed=len(rows)-len(ps)
    for i,(label,m,x,y,z) in enumerate(rows,start):
        p=ps[i-start-nfixed] if i>=start+nfixed else None
        ws.write(f"A{i}",label)
        ws.write(f"B{i}",len(p.origins) if p else 1)
        if p:
            ws.write_formula(f"C{i}",f"=$L$5*{p.area:.7f}/540000",num,m)
        else: ws.write_number(f"C{i}",m,num)
        ws.write_blank(f"D{i}",None,field)
        ws.write_formula(f"E{i}",f"=IF(ISNUMBER(D{i}),D{i},C{i})",num,m)
        if i==5:
            ws.write_formula("F5","=IF(ISNUMBER(L7),L7,L18)",answer,bx)
        else:
            ws.write_number(f"F{i}",x,field)
        ws.write_number(f"G{i}",y,field)
        ws.write_number(f"H{i}",z,field)
        ws.write(f"I{i}","도안 순면적 × 원판 면밀도" if p else "구매 사양 또는 설계 추정")
    for cell in ("L5",):
        ws.data_validation(cell,{"validate":"decimal","criteria":">","value":0})
    ws.data_validation("L6",{"validate":"decimal","criteria":"between","minimum":0,"maximum":4*CELL})
    ws.data_validation("L7",{"validate":"decimal","criteria":"between","minimum":BAT_MIN,"maximum":BAT_MAX})
    ws.data_validation(f"D5:D{end}",{"validate":"decimal","criteria":">=","value":0})
    value(9,"완성 무게 g",mass,"선체·셀·배선·글루·테이프를 모두 포함.",f"=SUM(E5:E{end})")
    for n,col,k,v in zip((10,11,12),"FGH","xyz",cg):
        value(n,"무게중심 "+k+" mm",v,"질량 가중 중심.",f'=IF(L9>0,SUMPRODUCT(E5:E{end},{col}5:{col}{end})/L9,0)')
    value(13,"평균 잠김 mm",draft,"양쪽 직육면체 부력통 수선면적 21,600 mm². 구동부 배수는 생략.",f"=L9*1000/{A}")
    value(14,"좌우 초기 복원높이 mm",gm,"양수일 때 작은 각도에서 복원.",f"=IF(L9>0,L13/2+{IROLL}/(1000*L9)-L12,0)")
    value(15,"앞뒤 초기 복원높이 mm",gml,"정수 중 소각 근사.",f"=IF(L9>0,L13/2+{IPITCH}/(1000*L9)-L12,0)")
    value(16,"좌우 기울기 °",heel,"양수면 +y 쪽이 잠김. 목표 ±3°.",'=IF(L14>0,DEGREES(ATAN(L11/L14)),0)')
    value(17,"수평을 맞추는 배터리 중심 x",target,"범위를 벗어나면 전자 선반 위 부품과 배선 위치도 조절.",
          f"=IF(E5>0,(120*L9-SUMPRODUCT(E6:E{end},F6:F{end}))/E5,0)")
    value(18,"레일에서 권장하는 x",bx,"선미에서 160~185 mm. 도안 눈금 사이를 보간.",
          "=ROUND(MAX(160,MIN(185,L17)),1)")
    value(19,"앞뒤 기울기 °",trim,"양수면 뱃머리가 더 잠김.",'=IF(L15>0,DEGREES(ATAN((L10-120)/L15)),0)')
    value(20,"선미 중앙 수면 높이 mm",stern,"옆벽의 5 mm 눈금으로 물높이를 비교.","=L13-120*TAN(RADIANS(L19))")
    value(21,"선수 중앙 수면 높이 mm",bow,"선미와 같은 기준으로 바닥부터 측정.","=L13+120*TAN(RADIANS(L19))")
    value(22,"전자실 하단까지 여유 mm",free,"바닥판 하단 z75와 가장 높은 수면 사이. 목표 25 mm 이상.",
          "=75-MAX(L20,L21)-82.5*ABS(TAN(RADIANS(L16)))")
    value(23,"프로펠러 윗끝 잠김 하한 mm",prop_depth,"Ø36 회전영역 전체를 포함한 보수적 값. 목표 3 mm 이상.",
          f"=L13+({PROP_X}-120)*TAN(RADIANS(L19))-18*ABS(TAN(RADIANS(L16)))-{PROP_TOP}-11*ABS(TAN(RADIANS(L19)))")
    value(24,"한 칸 기하학적 공기량 mL",CELL,"112.5 × 35 × 55 mm. 네 칸은 서로 독립.")
    value(25,"네 칸 유효 공기 mL",air,"네 칸이 건조하게 밀폐된 조건. 폼 자체의 부양력은 여유로 남김.","=4*L24-L6")
    value(26,"10% 여유에 필요한 공기 mL",1.1*mass,"민물에서 1 mL가 약 1 g 지지.","=1.1*L9")
    value(27,"10% 목표 대비 여유 mL",air-1.1*mass,"음수면 침수 여유 부족.","=L25-L26")
    value(28,"첫 시험 더미 포함 총무게 g",math.ceil(mass),"완성 질량에 맞춰 선체에 필요한 만큼만 추를 더함.","=ROUNDUP(L9,0)")
    value(29,"모든 폼 조각의 순질량 g",area*SHEET_G/540000,"원판 전체에서 배에 들어간 조각만 합산.",f"=SUM(E{start+nfixed}:E{end})")
    ws.write("K30","계산 판정")
    ws.write_formula("L30",'=IF(OR(L9<=0,E5<=0,L14<=0,L15<=0,L17<160,L17>185,ABS(L16)>3,ABS(L19)>3,L22<25,L23<3,L27<0,MIN(L20,L21)-82.5*ABS(TAN(RADIANS(L16)))<=0,MAX(L20,L21)+82.5*ABS(TAN(RADIANS(L16)))>=65),"다시 조정","범위 안")',answer,"범위 안")
    ws.write("M30","한쪽 바닥이 들리거나 부력통 윗면이 잠기면 이 계산의 적용 범위를 벗어남.")
    ws.conditional_format("L30",{"type":"text","criteria":"containing","value":"다시","format":warn})
    ws.write_row("K32",["시험 총무게 g","수평 잠김 mm","부력통 윗면까지 mm"],header)
    for n,test in enumerate((400,500,600),33):
        ws.write_number(f"K{n}",test)
        ws.write_formula(f"L{n}",f"=K{n}*1000/{A}",num,test*1000/A)
        ws.write_formula(f"M{n}",f"=65-L{n}",num,H-test*1000/A)
    wb.close()
    return dict(mass=mass,bx=bx,cg=cg,draft=draft,free=free,heel=heel,trim=trim,
                air=air,prop_depth=prop_depth,area=area,foam=area*SHEET_G/540000,stern=stern,bow=bow)


if __name__=="__main__":
    from foam_pages import patterns, guide
    OUT.mkdir(parents=True,exist_ok=True)
    parts=panels()
    gap=validate(parts)
    data=workbook(parts)
    patterns(parts)
    guide(parts,data,gap)
    wiring="아틀란티스_보트_점퍼선배선도.svg"
    shutil.copyfile(Path(__file__).resolve().parents[1]/wiring,OUT/wiring)
    with ZipFile(OUT.parent/"Atlantis-foam-kit.zip","w",ZIP_DEFLATED) as bundle:
        for name in ("재단도안_A4_실물크기.pdf","그림_조립안내.pdf","무게중심과_부력.xlsx",wiring):
            bundle.write(OUT/name,name)
    print("School foam kit:",data,"steering samples minimum mm",gap)
