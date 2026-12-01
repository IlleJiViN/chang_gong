"""Flat 5 mm panels, assembly coordinates and freshwater test model. All lengths in mm."""
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
import math
from pathlib import Path
import cadquery as cq

OUT = Path(__file__).resolve().parents[1] / "build" / "atlantis-foam"
T, L, W, H, GAP = 5, 240, 45, 65, 75
SPAN = 2*W+GAP
A = 2*L*W
IROLL = 2*(L*W**3/12 + L*W*((GAP+W)/2)**2)
IPITCH = 2*W*L**3/12
CELL = ((L-3*T)/2)*(W-2*T)*(H-2*T)/1000
ANGLE, PROP_X, PROP_Z, R, PIVOT = 28, -32, -6, 18, 15
RAD = math.radians(ANGLE)
PROP_TOP = PROP_Z+R*math.cos(RAD)+2*math.sin(RAD)
BAT_MIN, BAT_MAX = 160,185
SHEET_G, GLUE_LOSS = 270,25   # Unmeasured design inputs: sheet grams, adhesive inside all four cells mL.


def rect(w,h,x=0,y=0):
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]


def axis_z(x):
    return PROP_Z+(x-PROP_X)*math.tan(RAD)


def at(u):
    return PROP_X+u*math.cos(RAD),PROP_Z+u*math.sin(RAD)


def coord(plane,point,origin):
    u,v,w=point
    delta={"XY":(u,v,w),"XZ":(u,w,v),"YZ":(w,u,v)}[plane]
    return tuple(a+b for a,b in zip(origin,delta))


def outline_wire(poly,plane,origin):
    return cq.Wire.makePolygon([coord(plane,(*point,0),origin) for point in poly],close=True)


@dataclass
class Panel:
    key: str
    name: str
    shape: list
    plane: str
    origins: list
    holes: list=field(default_factory=list)
    marks: list=field(default_factory=list)  # (x0,y0,x1,y1) registration, never a through cut

    @property
    def size(self):
        return tuple(max(p[i] for p in self.shape) for i in (0,1))

    @cached_property
    def flat(self):
        return cq.Solid.extrudeLinear(outline_wire(self.shape,"XY",(0,0,0)),
                   [outline_wire(h,"XY",(0,0,0)) for h in self.holes],(0,0,T))

    @cached_property
    def solids(self):
        return [cq.Solid.extrudeLinear(outline_wire(self.shape,self.plane,o),
                [outline_wire(h,self.plane,o) for h in self.holes],
                coord(self.plane,(0,0,T),(0,0,0))) for o in self.origins]

    @property
    def area(self):
        return self.flat.Volume()/T*len(self.origins)

    @property
    def center(self):
        c=self.flat.Center().toTuple()
        points=[coord(self.plane,c,o) for o in self.origins]
        return tuple(sum(p[i] for p in points)/len(points) for i in range(3))


def yoke(key,x,motor=False):
    """Same upright 75 mm span for each crosspiece. End ears glue to the tunnel walls."""
    mount_z=axis_z(x)-(9 if motor else 3)/math.cos(RAD)
    bottom=33 if motor else math.floor(mount_z-7)
    seat=mount_z-bottom
    half=10.6 if motor else 3.3
    top=65 if motor else 37
    shoulder=seat+(8 if motor else 3.8)
    shape=[(0,top-bottom-14),(29,0),(46,0),(75,top-bottom-14),(75,top-bottom),
           (67,top-bottom),(37.5+half+3,shoulder),(37.5+half,shoulder),
           (37.5+half,seat),(37.5-half,seat),(37.5-half,shoulder),
           (37.5-half-3,shoulder),(8,top-bottom),(0,top-bottom)]
    return Panel(key,("모터" if motor else "고정관")+" 받침 "+str(x),shape,"YZ",[(x,-37.5,bottom)])


def panels():
    ys=(-SPAN/2,GAP/2)
    sides=[(0,y,5) for y in (-82.5,-42.5,37.5,77.5)]
    end_marks=[(x,0,x,45) for x in (5,117.5,122.5,235)]
    side_marks=[(x,0,x,55) for x in (5,117.5,122.5,235)]
    for x,top in ((0,37),(15,37),(76,65),(89,65)):
        side_marks.extend([(x,top-19,x+5,top-19),(x,top-5,x+5,top-5)])
    arm=[(0,3),(14,3),(68,0),(97,0),(97,24),(68,24),(14,21),(0,21)]
    # Local X,Z for rudder blade. Tenon passes through both laminations and the arm.
    blade=[(0,0),(30,0),(30,31),(27,37),(27,70),(24,70),(24,75),
           (14,75),(14,70),(12,70),(12,37),(0,37)]
    return [
        Panel("A","바닥",rect(240,45),"XY",[(0,y,0) for y in ys],marks=end_marks+
              [(0,5,240,5),(0,40,240,40)]),
        Panel("B","긴 옆벽",rect(240,55),"XZ",sides,marks=side_marks),
        Panel("C","끝벽 · 가운데 칸막이",rect(35,55),"YZ",
              [(x,y+5,5) for y in ys for x in (0,117.5,235)]),
        Panel("D","부력통 뚜껑",rect(240,45),"XY",[(0,y,60) for y in ys],
              marks=[(78,0,78,45)]),
        Panel("E","서보 다리판",rect(78,165),"XY",[(0,-82.5,65)],
              holes=[rect(41.4,20.6,4.6,72.2)]+[rect(9,3,x,y) for x in (13,33) for y in (65,97)],
              marks=[(0,45,78,45),(0,120,78,120)]),
        yoke("F",0),yoke("G",15),yoke("H",76,True),yoke("J",89,True),
        Panel("K","앞 갑판 높임띠",rect(162,15),"XY",
              [(78,y,z) for y in (-70,55) for z in (65,70)]),
        Panel("L","전자실 바닥",rect(162,165),"XY",[(78,-82.5,75)],
              marks=[(0,10,162,10),(0,155,162,155),(0,82.5,162,82.5),
                     (5,15,5,150),(32,48.5,158,48.5),(32,56.5,158,56.5),
                     (32,108.5,158,108.5),(32,116.5,158,116.5)]+
                    [(x-78,38,x-78,46) for x in range(160,186,5)]),
        Panel("M","전자실 긴 벽",rect(162,67),"XZ",[(78,-72.5,80),(78,67.5,80)],
              marks=[(15,35,149,35)]),
        # Forward closure laps the front edge from outside; 5 mm bow overhang.
        Panel("N","전자실 앞벽",rect(145,72),"YZ",[(240,-72.5,75)]),
        Panel("P","전자실 뒤벽",[(0,0),(135,0),(135,67),(91,67),(91,59),
              (78,59),(78,67),(0,67)],"YZ",[(78,-67.5,80)]),
        Panel("Q","배터리 옆 가이드",rect(126,8),"XY",[(110,y,80) for y in (-34,26)]),
        Panel("S","전자 선반 받침띠",rect(136,10),"XZ",[(96,y,105) for y in (-67.5,62.5)]),
        Panel("T","전자 선반",[(0,0),(136,0),(136,132),(0,132),(0,91),(12,91),
              (12,72),(0,72)],"XY",[(84,-66,115)],
              marks=[(5,8,89,8),(5,8,5,62),(13,79,68,79),(13,79,13,107),
                     (100,99,122,99),(100,99,100,121)]),
        Panel("U","전자실 덮개",rect(167,145),"XY",[(78,-72.5,147)]),
        Panel("V","서보 덮개 옆벽",rect(73,36),"XZ",[(0,-26,70),(0,21,70)]),
        Panel("W","서보 덮개 끝벽",[(0,0),(8,0),(8,4),(34,4),(34,0),(42,0),
              (42,36),(33,36),(33,29),(23,29),(23,36),(0,36)],"YZ",[(0,-21,70),(68,-21,70)]),
        Panel("X","서보 덮개 지붕",rect(73,52),"XY",[(0,-26,106)]),
        Panel("Y","방향타 가로팔",arm,"XY",[(-68,-12,49)],
              holes=[rect(10.4,10.4,2.8,6.8),rect(5,5,80.5,9.5)],
              marks=[(71,12,95,12),(83,2,83,22)]),
        Panel("Z","방향타 날개",blade,"XZ",[(-79,-5,-21),(-79,0,-21)]),
    ]


def cuboid(x,y,z,dx,dy,dz):
    return cq.Solid.makeBox(dx,dy,dz,(x,y,z))


def axle(u,r,length):
    x,z=at(u)
    return cq.Solid.makeCylinder(r,length,(x,0,z),(math.cos(RAD),0,math.sin(RAD)))


def motor_box(u,length,width,height):
    return cuboid(u,-width/2,-height/2,length,width,height).rotate(
        (0,0,0),(0,1,0),-ANGLE).translate((PROP_X,0,PROP_Z))


def gear(bx=171):
    return dict(battery=cuboid(bx-49.9,-24.1,80,99.8,48.2,24),
        plug=cuboid(bx-49.9-23.5,-7,83,23.5,14,16),
        bread=cuboid(89,-58,120,84,54,8.5),imu=cuboid(101,-19,129,25,15,5),
        esp=cuboid(97,13,120,55,28,14),driver=cuboid(184,33,120,22,22,14),
        usb=cuboid(152,20,121,24,14,11),servo=cuboid(5,-9.9,57,40.6,19.8,42.9),
        ears=cuboid(.5,-10,70,4.5,20,2).fuse(cuboid(45.6,-10,70,7,20,2)),
        horn=cuboid(2,-3,54,26,6,2),prop=axle(-2,R,4),
        shaft=axle(0,1.5,100),sleeve=axle(34.7,3,25).cut(axle(34,1.7,27)),
        coupler=axle(94,4.5,22),motor=motor_box(117,22,20.6,18),
        cap=motor_box(139,5,19,17),motor_shaft=axle(109,1,8),
        tabs=motor_box(144,2,14,7))


def masses(ps):
    # Masses other than the sheet are assumptions until weighed.
    rows=[("전원 모듈 + 셀 2개",135,171,0,92),
          ("MG996R + 기본 암",55,25,0,78),("DC 모터",18,*motor_mass_center()),
          ("금속 축 키트 전체",22,8,0,15),("빵판 + IMU",40,131,-30,127),
          ("ESP32 + DRV8833",16,145,29,127),("전선 · USB",16,130,10,99),
          ("굳힌 글루",28,115,0,53),("절연테이프",30,118,0,49)]
    for p in ps:
        rows.append((p.key+" "+p.name,p.area*SHEET_G/540000,*p.center))
    return rows


def motor_mass_center():
    x,z=at(130)
    return x,0,z


def hydro(rows):
    mass=sum(r[1] for r in rows)
    cg=[sum(r[1]*r[j] for r in rows)/mass for j in (2,3,4)]
    draft=1000*mass/A
    gm=draft/2+IROLL/(1000*mass)-cg[2]
    gml=draft/2+IPITCH/(1000*mass)-cg[2]
    heel=math.degrees(math.atan(cg[1]/gm))
    trim=math.degrees(math.atan((cg[0]-L/2)/gml))
    return mass,cg,draft,gm,gml,heel,trim


def validate(ps):
    shapes=[(p.key,s) for p in ps for s in p.solids]
    @lru_cache(None)
    def bounds(shape):
        b=shape.BoundingBox()
        return ((b.xmin,b.xmax),(b.ymin,b.ymax),(b.zmin,b.zmax))
    def separation(a,b):
        return max(max(alo-bhi,blo-ahi) for (alo,ahi),(blo,bhi) in zip(bounds(a),bounds(b)))
    def clear(a,b,label):
        if separation(a,b)<-1e-6:
            volume=a.intersect(b).Volume()
            assert volume<.025,(label,volume)
    for i,(key,s) in enumerate(shapes):
        assert s.isValid() and len(s.Solids())==1,key
        for other,t in shapes[:i]: clear(s,t,(key,other))
    pieces={p.key:p for p in ps}
    for idx in (0,1):
        wetted=[s for k,s in shapes if k in "ABCD" and (s.Center().y>0)==bool(idx)]
        joined=wetted[0].fuse(*wetted[1:]).clean().Solids()
        assert len(joined)==1
        hull=joined[0]
        air=[abs(cq.Solid.makeSolid(s).Volume())/1000 for s in hull.Shells()
             if not s.isSame(hull.outerShell())]
        assert len(air)==2 and all(abs(v-CELL)<.001 for v in air),(idx,air)
    g=gear()
    for key,solid in g.items():
        for n,p in shapes: clear(solid,p,(key,n))
    for x in (BAT_MIN,BAT_MAX):
        b=gear(x)
        for key in ("battery","plug"):
            for n,p in shapes: clear(b[key],p,(x,key,n))
            for k in ("motor","servo","bread","usb"): clear(b[key],g[k],(x,key,k))
    for k in ("motor","cap","coupler","shaft","motor_shaft"):
        for n in ("servo","ears","horn"):
            clear(g[k],g[n],(k,n))
    rudder=pieces["Y"].solids[0].fuse(*pieces["Z"].solids)
    fixed=[s for k,s in shapes if k not in ("Y","Z")]+[g[k] for k in ("prop","sleeve","shaft","coupler","servo")]
    gap=999
    for deg in range(-30,31,2):
        r=rudder.rotate((PIVOT,0,0),(PIVOT,0,1),deg)
        for s in fixed:
            assert separation(r,s)>2 or r.distance(s)>2,("steering",deg)
        gap=min(gap,r.distance(g["prop"]))
    # At most one degree to nearest sample, radius under 96 mm.
    assert gap-96*math.radians(1)>3
    return gap
