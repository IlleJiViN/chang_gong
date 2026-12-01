"""Compute hydrostatics from the retained slicer mass and export the Korean build kit."""
import csv
import json
import math

import xlsxwriter

from boat import ANGLE, BAT_X, TRAVEL, JOIN_Z, OUT, OUTLINE, COMMON, SCHOOL, EXIT_Z

GEOM=json.loads((OUT/"geometry.json").read_text())
with (OUT/"slice.csv").open(encoding="utf-8-sig") as f:
    SLICES={row["part"]:row for row in csv.DictReader(f)}


def waterplane():
    area=mx=ix=iy=0.
    for (x,y),(u,v) in zip(OUTLINE,OUTLINE[1:]+OUTLINE[:1]):
        k=x*v-u*y
        area+=k/2
        mx+=(x+u)*k/6
        ix+=(y*y+y*v+v*v)*k/12
        iy+=(x*x+x*u+u*u)*k/12
    center=mx/area
    return area,center,ix,iy-area*center**2


def workbook():
    wb=xlsxwriter.Workbook(OUT/"무게중심과_부력.xlsx")
    header=wb.add_format({"bg_color":"#23555C","font_color":"white","bold":True,"text_wrap":True})
    number=wb.add_format({"num_format":"0.00"})
    edit=wb.add_format({"bg_color":"#D6EFF6","num_format":"0.00"})
    result=wb.add_format({"bold":True,"num_format":"0.00","font_color":"#105E50"})
    fail=wb.add_format({"bg_color":"#F6BAB0"})
    area,cb,ix,iy=waterplane()
    summaries={}
    for mode,name in [("school","학교 분할형"),("mono","일체형")]:
        school=mode=="school"
        prints=(SCHOOL if school else ["hull"])+COMMON
        rows=[["전원 모듈 + 셀 2개",135,BAT_X,-6.5,28,"셀 94 g + 모듈 41 g 추정"]]
        for p in prints:
            r=SLICES[p]
            rows.append([p,float(r["part_g"]),*[float(r["cg_"+k+"_mm"]) for k in "xyz"],
                         "장착되는 압출 선분 질량과 좌표"])
        rows += [["MG996R + 기본 암",55,28.3,0,47,"구매 사양. 고정구는 별도"],
                 ["DC 모터",18,70,0,27,"추정"],["프로펠러 + 축 + 커플러",22,-11,0,8,"추정"],
                 ["조향 부싱·O링·체결구",5,18,0,80,"추정"],["빵판 + IMU",40,135,-22,50,"추정"],
                 ["ESP32 + DRV8833",16,134,31,49,"추정"],["나사·밴드·패킹·접착제",20,109,0,52,"경화한 갑판 접착제 포함 추정"],
                 ["케이블과 점퍼",16,158,0,45,"여분은 앞쪽에 묶기"],
                 ["분할 접합 보강재",12 if school else 0,100,0,34,"분할형만 사용"]]
        M=sum(r[1] for r in rows)
        cx=sum(r[1]*r[2] for r in rows)/M
        target=BAT_X+(cb-cx)*M/rows[0][1]
        rows[0][2]=round(min(max(target,BAT_X-TRAVEL),BAT_X+TRAVEL),1)
        cg=[sum(r[1]*r[j] for r in rows)/M for j in (2,3,4)]
        V=M*1000
        draft=V/area
        gm=draft/2+ix/V-cg[2]
        gml=draft/2+iy/V-cg[2]
        heel=math.degrees(math.atan(cg[1]/gm))
        trim=math.degrees(math.atan((cg[0]-cb)/gml))
        stern=draft-cb*math.tan(math.radians(trim))
        bow=draft+(225-cb)*math.tan(math.radians(trim))
        high=max(stern,bow)+75*abs(math.tan(math.radians(heel)))
        prop_top=EXIT_Z-56*math.sin(math.radians(ANGLE))+18*math.cos(math.radians(ANGLE))
        sub=draft+(-58-cb)*math.tan(math.radians(trim))-18*abs(math.tan(math.radians(heel)))-prop_top
        air=GEOM["air_ml"][mode]
        capacity=sum(air.values())
        printed=sum(float(SLICES[k]["part_g"]) for k in prints)
        print(f"{name}: print={printed:.1f} g  total={M:.1f} g  air={capacity:.1f} mL  need={M*1.1:.1f} mL  "
              f"trim battery={target:.1f} mm  heel={heel:.2f}°  draft={draft:.1f} mm  hatch={75-high:.1f} mm",flush=True)
        assert gm>0 and gml>0 and abs(heel)<=3 and 75-high>=25 and sub>0 and capacity>=1.1*M
        assert BAT_X-TRAVEL<=target<=BAT_X+TRAVEL,"Battery rail must reach static trim"
        summaries[mode]=dict(name=name,printed=printed,mass=M,air=capacity,cells=air,
            minimum=1.1*M,battery=rows[0][2],draft=draft,stern=stern,bow=bow,
            free=75-high,heel=heel,trim=trim,gap=GEOM["prop_rudder_gap_mm"])
        ws=wb.add_worksheet(name)
        ws.freeze_panes(4,1)
        for col,width in [("A:A",30),("B:D",13),("E:G",10),("H:H",42),("J:J",34),("K:K",16),("L:L",52)]:
            ws.set_column(col,width)
        ws.merge_range("A1:L1",name+"   |   민물 정수면 · 길이 mm / 무게 g / 공기 mL",header)
        ws.merge_range("A2:H2","하늘색 C열에 저울값을 입력하세요. 배터리 위치 E5를 옮기면 수면과 기울기도 바뀝니다.")
        ws.write_row("A4",["항목","예상 g","실측 g","적용 g","앞뒤 x","좌우 y","높이 z","근거"],header)
        end=len(rows)+4
        for i,(label,m,x,y,z,note) in enumerate(rows,5):
            ws.write(f"A{i}",label)
            ws.write_number(f"B{i}",m,number)
            ws.write_blank(f"C{i}",None,edit)
            ws.write_formula(f"D{i}",f'=IF(ISNUMBER(C{i}),C{i},B{i})',result,m)
            for col,v in zip("EFG",(x,y,z)):
                ws.write_number(f"{col}{i}",v,edit)
            ws.write(f"H{i}",note)
        ws.data_validation(f"C5:C{end}",{"validate":"decimal","criteria":">=","value":0})
        ws.data_validation("E5",{"validate":"decimal","criteria":"between","minimum":BAT_X-TRAVEL,"maximum":BAT_X+TRAVEL})
        ws.write_row("J4",["결과","계산값","읽는 법"],header)
        def metric(i,k,v,formula=None,note=""):
            ws.write(f"J{i}",k)
            if formula:
                ws.write_formula(f"K{i}",formula,result,v)
            else:
                ws.write_number(f"K{i}",v,number)
            ws.write(f"L{i}",note)
        metric(5,"완성 무게 g",M,f"=SUM(D5:D{end})")
        metric(6,"장착한 출력물 무게 g",printed,f"=SUM(D6:D{5+len(prints)})","지지대·브림·시험편 제외")
        for i,col,v,label in zip((7,8,9),"EFG",cg,("앞뒤 x","좌우 y","높이 z")):
            metric(i,"무게중심 "+label,v,f"=SUMPRODUCT(D5:D{end},{col}5:{col}{end})/K5")
        metric(10,"평균 잠김 깊이 mm",draft,f"=K5*1000/{area}")
        metric(11,"가로 복원높이 mm",gm,f"=K10/2+{ix}/(K5*1000)-K9","양수일 때 초기 기울기 계산 유효")
        metric(12,"세로 복원높이 mm",gml,f"=K10/2+{iy}/(K5*1000)-K9")
        metric(13,"좌우 기울기 °",heel,"=DEGREES(ATAN(K8/K11))","목표 절댓값 3° 이하")
        metric(14,"앞뒤 기울기 °",trim,f"=DEGREES(ATAN((K7-{cb})/K12))","양수면 뱃머리가 더 잠김")
        metric(15,"선미 수면 높이 mm",stern,f"=K10-{cb}*TAN(RADIANS(K14))")
        metric(16,"선수 수면 높이 mm",bow,f"=K10+(225-{cb})*TAN(RADIANS(K14))")
        metric(17,"점검구까지 최소 여유 mm",75-high,"=75-MAX(K15,K16)-75*ABS(TAN(RADIANS(K13)))","외접사각형을 사용한 보수적 하한 · 목표 25 mm")
        metric(18,"프로펠러 윗끝 잠김 mm",sub,f"=K10+(-58-{cb})*TAN(RADIANS(K14))-18*ABS(TAN(RADIANS(K13)))-{prop_top}")
        metric(19,"수평에 필요한 배터리 x",target,f"=E5+({cb}-K7)*K5/D5","레일 바깥이면 부품 위치를 다시 조정")
        metric(20,"레일 안 권장 배터리 x",rows[0][2],f"=ROUND(MAX({BAT_X-TRAVEL},MIN({BAT_X+TRAVEL},K19)),1)")
        for i,k,label in [(21,"port","선미 좌현"),(22,"starboard","선미 우현"),(23,"bow","뱃머리")]:
            metric(i,label+" 밀폐 공기 mL",air[k],note="접착 후 CAD가 찾은 빈 공간")
        metric(24,"밀폐 공기 합계 mL",capacity,"=SUM(K21:K23)")
        metric(25,"10% 여유 포함 필요 공기 mL",1.1*M,"=1.1*K5","민물 1 mL가 1 g 지지 · 벽과 접착제 질량은 K5에 포함")
        metric(26,"목표를 넘는 공기 mL",capacity-1.1*M,"=K24-K25","세 공기칸이 밀폐됐을 때. 0 이상")
        metric(27,"침수 후 지지 가능 질량 여유 g",capacity-M,"=K24-K5","다른 부품의 배수 부피를 무시한 보수적 값")
        metric(28,"더미 시험 총무게 g",math.ceil(M),"=ROUNDUP(K5,0)","선체와 추를 합친 질량")
        ws.conditional_format("K26",{"type":"cell","criteria":"<","value":0,"format":fail})
        ws.conditional_format("K17",{"type":"cell","criteria":"<","value":25,"format":fail})
    wb.close()
    return summaries


if __name__=="__main__":
    from drawings import guide
    guide(workbook(),SLICES)
