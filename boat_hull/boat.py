"""Atlantis printable hull. Millimetres, origin on the keel at the centre of the stern."""
import argparse
import json
import math
from pathlib import Path

import cadquery as cq
import trimesh

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "build" / "atlantis"
OUTLINE = [(0,-75),(150,-75),(225,-30),(225,30),(150,75),(0,75)]
WALL, FLOOR, RIM = 1.6, 2, 73
BULK, BOW_WALL, AIR_Y = 89.5, 184, 18.5
BAT_X, TRAVEL = 138, 15
ANGLE, EXIT_Z, PIVOT, JOIN_Z = 14.5, 9, 18, 49.5
PLATE_SCREWS = [(x,y) for x in (92.8,176.7) for y in (-44,44)]
DRIVE = [(3.8,-15),(77.5,-15),(77.5,15),(3.8,15)]
ELECTRONICS = [(90.65,-55),(173,-55),(180,-52.8),(180,52.8),(173,55),(90.65,55)]
DRIVE_SCREWS = [(x,y) for x in (8,43,78) for y in (-19.5,19.5)]
BOARD_SCREWS = [(x,y) for x in (103,141,167) for y in (-59.5,59.5)] + [
    (86.45,-40),(86.45,0),(86.45,40),(184.35,-39),(184.35,0),(184.35,39)]
COMMON = ["deck","drive_hatch","electronics_hatch","battery_plate","electronics_tray",
          "tube_insert","steering_hub","rudder_arm"]
SCHOOL = ["aft_tub","fore_tub","upper_rim"]


def wire(points, z, offset=0):
    p = cq.Workplane("XY").polyline(points).close()
    if offset:
        p = p.offset2D(offset, kind="intersection")
    return p.val().translate((0,0,z))


def prism(points,z,h,offset=0):
    return cq.Solid.extrudeLinear(wire(points,z,offset),[],(0,0,h))


def box(x0,x1,y0,y1,z0,z1):
    return cq.Solid.makeBox(x1-x0,y1-y0,z1-z0,(x0,y0,z0))


def pin(x,y,z,dia,length,axis=(0,0,1)):
    return cq.Solid.makeCylinder(dia/2,length,(x,y,z),axis)


def on_axis(s):
    return s.rotate((0,0,0),(0,1,0),-ANGLE).translate((0,0,EXIT_Z))


def axial_pin(u,d,length):
    return on_axis(pin(u,0,0,d,length,(1,0,0)))


def hull():
    outer = prism(OUTLINE,0,RIM)
    shell = outer.cut(prism(OUTLINE,FLOOR,RIM,-WALL))
    additions = [box(BULK-.9,BULK+.9,-75,75,1,RIM),
                 box(BOW_WALL-.8,BOW_WALL+.8,-56,56,1,RIM)]
    for side in (-1,1):
        y = side*AIR_Y
        additions.append(box(0,BULK,y-.8,y+.8,1,RIM))
    holes = [pin(BULK-2,0,60,7,5,(1,0,0)), axial_pin(-15,12.4,38),
             axial_pin(-12,15.4,11.2)]
    additions.extend([axial_pin(-.8,16,13),box(0,13,-7.8,7.8,1,14)])
    for x,y in DRIVE_SCREWS + BOARD_SCREWS:
        # Blind screw towers are bonded into the deck. Taper their bases from an adjacent wall.
        if (x,y) in DRIVE_SCREWS:
            foot = (x,math.copysign(AIR_Y,y))
        elif x in (86.45,184.35):
            foot = (BULK if x<BULK else BOW_WALL,y)
        else:
            foot = (x,math.copysign(min(74,74-.6*max(0,x-150)),y))
        additions.append(cq.Solid.makeLoft([cq.Wire.makeCircle(1,(*foot,48),(0,0,1)),
                      cq.Wire.makeCircle(3.5,(x,y,66),(0,0,1))],ruled=True))
        additions.append(pin(x,y,66,7,7))
        holes.append(pin(x,y,68,2.1,6))
    for x,y in PLATE_SCREWS:
        start,end = (89,95) if x<100 else (174,184)
        for z in (14.5,41):
            if x>100 and z==41:
                clip_y=10 if y<0 else 47
                additions.extend([box(179.1,184,clip_y-3,clip_y+3,32,44.8),
                                  box(174,184,clip_y-3,clip_y+3,40.3,41),
                                  box(176.3,184,clip_y-3,clip_y+3,43.2,44.8)])
                continue
            root = start if x<100 else end
            tip = end if x<100 else start
            face = cq.Wire.makePolygon([(root,y-3.7,z-abs(tip-root)-4),
                    (tip,y-3.7,z-4),(tip,y-3.7,z),(root,y-3.7,z)],close=True)
            additions.append(cq.Solid.extrudeLinear(face,[],(0,7.4,0)))
            holes.append(pin(x,y,z-4.8,1.7,5))
    for x in (4.8,52):
        for y in (-5.2,5.2):
            wall=math.copysign(AIR_Y,y)
            tip=math.copysign(2.4,y)
            side=cq.Wire.makePolygon([(x-2.9,wall,36),(x-2.9,tip,50),
                        (x-2.9,tip,55.8),(x-2.9,wall,55.8)],close=True)
            additions.append(cq.Solid.extrudeLinear(side,[],(5.8,0,0)))
            holes.append(pin(x,y,50,2.1,6))
    saddle = box(55,84,-12,12,1,34).cut(on_axis(box(49,96,-10.9,10.9,-9.5,40)))
    for x in (61,75):
        saddle=saddle.cut(box(x-1.8,x+1.8,-13,13,10,13))
    return shell.fuse(*additions,saddle).cut(*holes).intersect(outer).clean()


def deck():
    sheet=prism(OUTLINE,73,2)
    for y0,y1 in [(-69,-26),(26,69)]:
        for x0,x1 in [(6,42),(47,83)]:
            sheet=sheet.cut(box(x0,x1,y0,y1,74.42,76))
    # A recovery line goes through the raised eye above the sealed bow.
    base=box(189,220,-12,12,75,78)
    outline=[(191,-5,78),(217,-5,78),(213,-5,90),(197,-5,90)]
    eye=cq.Solid.extrudeLinear(cq.Wire.makePolygon(outline,close=True),[],(0,10,0))
    hole=cq.Wire.makePolygon([(199,-6,81),(209,-6,81),(209,-6,83),
                              (204,-6,88),(199,-6,83)],close=True)
    eye=eye.cut(cq.Solid.extrudeLinear(hole,[],(0,12,0)))
    return sheet.fuse(base,eye).cut(prism(DRIVE,72,4),prism(ELECTRONICS,72,4),
                *[pin(x,y,72,2.8,4) for x,y in DRIVE_SCREWS+BOARD_SCREWS]).clean()


def hatch(profile,screws,steering=False):
    plate=prism(profile,75,2.4,5.3).intersect(prism(OUTLINE,75,2.4))
    if not steering:
        plate=plate.fuse(*[pin(x,y,75,6.2,2.4) for x,y in screws])
    groove=cq.Solid.extrudeLinear(wire(profile,74.9,2.6),[wire(profile,74.9,.7)],(0,0,.85))
    holes=[pin(x,y,74,2.8,5) for x,y in screws]
    assert all(groove.distance(hole)>.12 for hole in holes)
    if steering:
        # Plain bearing 12 x 16 x 8, with an axial O-ring above it.
        plate=plate.fuse(pin(PIVOT,0,77.3,22,7.6))
        holes.extend([pin(PIVOT,0,74.9,16.2,8.1),pin(PIVOT,0,82.9,12.4,3),
                      pin(PIVOT,0,83.75,15.3,2)])
    return plate.cut(groove,*holes).clean()


def plate(top):
    z=41 if top else 14.5
    p=box(91.1,178.5 if top else 181,-52,52,z,z+1.8)
    holes=[]
    for x,y in PLATE_SCREWS:
        if not top or x<100:
            holes.extend([pin(x,y,z-.5,2.3,3),
                          cq.Solid.makeCone(1.15,2.23,1.08,(x,y,z+.73))])
    if top:
        # Stops on two edges of each board. Tape retains it vertically.
        for x0,x1,y0,y1 in [(95,114,3.7,5.1),(92,93.2,-40,-24),
                (100,116,21.3,22.6),(92,93.5,30,40),(157,171,3.4,4.7),(152,153.6,10,20)]:
            p=p.fuse(box(x0,x1,y0,y1,z+1.7,z+3.6))
        holes.extend([box(97,106,9,18,z-.2,z+2),box(120,142,-41,-16,z-.2,z+2),
                      box(110,132,31,42,z-.2,z+2),box(150,162,-43,-20,z-.2,z+2)])
        for x in (155,172):
            holes.append(box(x,x+2.5,31,40,z-.2,z+2))
    else:
        for y in (-27,21):
            for x0,x1 in [(93,133),(144,179.3)]:
                holes.append(box(x0,x1,y-2,y+2,z-.2,z+2))
        for x in (103,130,156):
            holes.append(box(x,x+12,-15,12,z-.2,z+2))
        for x in range(123,154,5):
            holes.append(box(x-.35,x+.35,47,52.1,z+.95,z+2))
    return p.cut(*holes).clean()


def insert(tube_od,shaft_od,seal_od,seal_width):
    end=14+seal_width
    return axial_pin(-4,15,3).fuse(axial_pin(-1,12,end+1)).cut(
        axial_pin(-5,tube_od+.25,17),axial_pin(11.9,shaft_od+.6,3),
        axial_pin(14,seal_od,end-13)).clean()


def hub():
    # Two M2 attachment positions, using the supplied straight/double servo horn.
    flange=pin(PIVOT,0,69.7,28,2.3)
    body=flange.fuse(pin(PIVOT,0,72,11.85,13.1),box(PIVOT-4,PIVOT+4,-4,4,85.1,91.65))
    return body.cut(pin(PIVOT,0,69.6,6.2,2),pin(PIVOT,0,84,2.45,9),
                    *[pin(PIVOT+dx,0,69.4,2.2,3) for dx in (-10,10)]).clean()


def rudder_arm():
    arm=prism([(PIVOT+7,-7),(PIVOT+7,7),(-77,3.5),(-77,-3.5)],85.1,6.8)
    stem=box(-77,-69,-2,2,10,85.3)
    blade=prism([(-69,-2),(-69,2),(-94,1.2),(-94,-1.2)],-26,43)
    return arm.fuse(stem,blade).cut(box(PIVOT-4.15,PIVOT+4.15,-4.15,4.15,84,93)).clean()


def coupon(tube_od):
    return box(0,68,0,21,0,4).cut(*[pin(x,10.5,-1,d,6) for x,d in
                    [(7,tube_od+.10),(20,tube_od+.25),(33,tube_od+.45),(53,16.2)]])


def equipment(bat_x=BAT_X,shaft_od=3):
    can=axial_pin(60,22,22).intersect(on_axis(box(59,83,-10.3,10.3,-9,9)))
    return dict(battery=box(bat_x-24.1,bat_x+24.1,-56.4,43.4,16.4,40),
        usb_A=box(bat_x-7,bat_x+7,43.4,66.9,19,33),motor=can,
        motor_cap=axial_pin(82,20,5).intersect(on_axis(box(81,88,-10,10,-8.7,8.7))),
        motor_tabs=on_axis(box(86,88,-7.5,-6,-4,4)).fuse(on_axis(box(86,88,6,7.5,-4,4))),
        motor_shaft=axial_pin(53,2,7),coupling=axial_pin(32,9,25),shaft=axial_pin(-62,shaft_od,100),
        prop=axial_pin(-60,36,4),servo=box(8,48.6,-9.9,9.9,26.6,67.1),
        servo_ears=box(2,8,-10,10,55.8,58).fuse(box(48.6,55,-10,10,55.8,58)),
        servo_horn=box(4,32,-3,3,67.7,69.7),bearing=pin(PIVOT,0,75,16,8).cut(pin(PIVOT,0,74,12,10)),
        breadboard=box(93.5,177.5,-51,3.3,42.8,51.3),imu=box(105,130,-7,8,54,58),
        esp=box(94,148.4,23,50.9,42.8,55),usb_micro=box(148.4,173,31,43,45,53),
        driver=box(154,176,5,27,42.8,55))


def clearance(parts,gear):
    def clear(a,b,label):
        overlap=a.intersect(b).Volume()
        assert overlap<.025,(label,overlap)
    for name,part in gear.items():
        for key in ("hull","deck","drive_hatch","electronics_hatch","electronics_tray","battery_plate"):
            clear(part,parts[key],(name,key))
    for x in (BAT_X-TRAVEL,BAT_X+TRAVEL):
        for key in ("battery","usb_A"):
            item=equipment(x)[key]
            for name in ("hull","deck","electronics_tray","battery_plate"):
                clear(item,parts[name],(x,key,name))
    for name in COMMON:
        clear(parts[name],parts["hull"],name)
    for name in ("drive_hatch","electronics_hatch"):
        clear(parts[name],parts["deck"],name)
    clear(parts["drive_hatch"],parts["electronics_hatch"],"hatches")
    gap=1000
    for angle in range(-30,31,2):
        blade=parts["rudder_arm"].rotate((PIVOT,0,0),(PIVOT,0,1),angle)
        gap=min(gap,gear["prop"].distance(blade))
        for name in ("hull","drive_hatch","deck"):
            clear(blade,parts[name],("steering",angle,name))
    # A point at radius 116 mm moves at most 2.03 mm between a sample and its neighbour.
    assert gap-2.03>3,gap
    return gap


def air_volumes(hull_solid,deck_solid):
    # Close the material interfaces exactly as glued. Internal closed shells are the captive air.
    closed=hull_solid.fuse(deck_solid).clean()
    cells={}
    assert len(closed.Solids())==1
    exterior=closed.Solids()[0].outerShell()
    for shell in closed.Shells():
        if shell.isSame(exterior):
            continue
        cavity=cq.Solid.makeSolid(shell)
        c=cavity.Center()
        name="bow" if c.x>BOW_WALL else ("port" if c.y>0 else "starboard")
        assert name not in cells,name
        cells[name]=abs(cavity.Volume())/1000
    assert set(cells)=={"bow","port","starboard"},cells
    return cells


def save_stl(folder,name,solid):
    assert solid.isValid() and len(solid.Solids())==1,name
    if name=="tube_insert":
        solid=solid.rotate((0,0,0),(0,1,0),ANGLE-90)
    if name=="rudder_arm":
        solid=solid.rotate((0,0,0),(1,0,0),90)
    if name=="electronics_hatch":
        solid=solid.rotate((0,0,0),(1,0,0),180)
    bb=solid.BoundingBox()
    solid=solid.translate((-(bb.xmin+bb.xmax)/2,-(bb.ymin+bb.ymax)/2,-bb.zmin))
    dest=folder/(name+".stl")
    cq.exporters.export(solid,str(dest),tolerance=.04,angularTolerance=.12)
    mesh=trimesh.load_mesh(dest)
    assert mesh.is_volume and len(mesh.split())==1 and all(mesh.extents+[8,8,0]<=[240,190,200]),name


def export(tube_od,shaft_od,seal_od,seal_width):
    if not (2<=tube_od<=9 and 0<shaft_od<tube_od and shaft_od+.6<seal_od<=9 and 2<=seal_width<=6):
        raise ValueError("Check measured sleeve, shaft and seal dimensions")
    parts=dict(hull=hull(),deck=deck(),drive_hatch=hatch(DRIVE,DRIVE_SCREWS,True),
        electronics_hatch=hatch(ELECTRONICS,BOARD_SCREWS),battery_plate=plate(False),
        electronics_tray=plate(True),tube_insert=insert(tube_od,shaft_od,seal_od,seal_width),
        steering_hub=hub(),rudder_arm=rudder_arm())
    gear=equipment(shaft_od=shaft_od)
    gap=clearance(parts,gear)
    air=air_volumes(parts["hull"],parts["deck"])
    print("Sealed air mL",air,"propeller clearance mm",gap,flush=True)
    gear["sleeve"]=axial_pin(-13,tube_od,25).cut(axial_pin(-14,shaft_od+.25,27))
    gear["lip_seal"]=axial_pin(14,seal_od,seal_width).cut(axial_pin(13,shaft_od,seal_width+2))
    for key in ("sleeve","lip_seal"):
        assert gear[key].intersect(parts["tube_insert"]).Volume()<.02
    h=parts["hull"]
    divider=box(BULK-1.8,BULK+1.8,-75,75,0,JOIN_Z)
    lower=h.fuse(divider).intersect(box(-1,226,-76,76,-1,JOIN_Z)).clean()
    school=dict(aft_tub=lower.intersect(box(-1,BULK,-76,76,-1,JOIN_Z)).clean(),
        fore_tub=lower.intersect(box(BULK,226,-76,76,-1,JOIN_Z)).clean(),
        upper_rim=h.intersect(box(-1,226,-76,76,JOIN_Z,74)).clean())
    school_air=air_volumes(lower.fuse(school["upper_rim"]),parts["deck"])
    props=dict(prop_rudder_gap_mm=gap,air_ml={"school":school_air,"mono":air},
              center={k:s.Center().toTuple() for k,s in (parts|school).items()})
    assembly=cq.Assembly(name="Atlantis")
    school_cad=cq.Assembly(name="School_hull")
    for key,solid in (parts|school|{"fit_coupon":coupon(tube_od)}).items():
        folder=OUT/("school_STL" if key in school else "STL")
        folder.mkdir(parents=True,exist_ok=True)
        save_stl(folder,key,solid)
        if key!="fit_coupon":
            (school_cad if key in school else assembly).add(solid,name=key)
    for name,solid in gear.items():
        assembly.add(solid,name="ref_"+name,color=cq.Color(.19,.51,.69,.65))
    assembly.export(str(OUT/"Atlantis.step"))
    school_cad.export(str(OUT/"School_hull.step"))
    (OUT/"geometry.json").write_text(json.dumps(props,indent=2))
    from drawings import preview
    preview(parts,gear,school)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg,default in [("tube-od",6),("shaft-od",3),("seal-od",8),("seal-width",3)]:
        parser.add_argument("--"+arg,type=float,default=default)
    a=parser.parse_args()
    export(a.tube_od,a.shaft_od,a.seal_od,a.seal_width)
