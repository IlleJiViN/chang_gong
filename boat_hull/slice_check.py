"""Completed toolpaths for estimation; raw G-code stays in the ignored build folder."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import subprocess
import trimesh
from boat import ANGLE, COMMON, SCHOOL

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "build" / "atlantis"


def statistics(path):
    x = y = e = retained = total = 0.
    kind = ""
    bounds = [math.inf, math.inf, -math.inf, -math.inf]
    seconds = reported_mass = 0.
    moment=[0.,0.,0.]
    z=height=0.
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("; estimated printing time (normal mode)"):
                seconds = sum(int(n)*{"d":86400,"h":3600,"m":60,"s":1}[u]
                              for n,u in re.findall(r"(\d+)([dhms])",line))
            elif line.startswith("; filament used [g]"):
                reported_mass = float(line.split("=")[1].strip())
            elif line.startswith(";TYPE:"):
                kind = line[6:].strip()
            elif line.startswith(";Z:"):
                z=float(line[3:])
            elif line.startswith(";HEIGHT:"):
                height=float(line[8:])
            elif line.startswith("G92 E"):
                e = float(line.split("E")[1].split()[0])
            elif line.startswith(("G0 ", "G1 ")):
                v = {k:float(n) for k,n in re.findall(r"([XYE])(-?\d+(?:\.\d+)?)",line.partition(";")[0])}
                nx, ny, ne = v.get("X",x), v.get("Y",y), v.get("E",e)
                if ne > e and (nx != x or ny != y):
                    bounds = [min(bounds[0],x,nx), min(bounds[1],y,ny),
                              max(bounds[2],x,nx), max(bounds[3],y,ny)]
                    total += ne-e
                    if kind and not kind.startswith(("Support","Skirt","Brim","Wipe")):
                        retained += ne-e
                        for i,pos in enumerate(((x+nx)/2,(y+ny)/2,z-height/2)):
                            moment[i]+=(ne-e)*pos
                x,y,e = nx,ny,ne
    assert seconds > 0 and 0 < retained <= total and reported_mass > 0, path
    assert min(bounds[:2]) >= .2 and bounds[2] <= 239.8 and bounds[3] <= 189.8, bounds
    return ([path.stem, int(seconds), round(reported_mass*retained/total,2), reported_mass,
            *[round(n,2) for n in bounds]], [n/retained for n in moment])


def assembled_center(stl,bed_center,cad_center):
    # Compare the deposited material with the solid STL in its print orientation,
    # then undo the print rotation before adding the offset to the CAD centroid.
    mesh=trimesh.load_mesh(stl)
    delta=bed_center-mesh.center_mass-[120,95,0]
    rotations={"rudder_arm":(-90,[1,0,0]),"electronics_hatch":(180,[1,0,0]),
               "tube_insert":(90-ANGLE,[0,1,0])}
    if stl.stem in rotations:
        angle,axis=rotations[stl.stem]
        delta=trimesh.transformations.rotation_matrix(math.radians(angle),axis)[:3,:3] @ delta
    return [round(n,3) for n in (delta+cad_center)]


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slicer",type=Path,help="prusa-slicer-console.exe")
    args=parser.parse_args()
    work=OUT.parent/"atlantis-slice"
    work.mkdir(parents=True,exist_ok=True)
    rows=[]
    centers=json.loads((OUT/"geometry.json").read_text())["center"]
    models=[OUT/"school_STL"/(key+".stl") for key in SCHOOL]
    models += [OUT/"STL"/(key+".stl") for key in ["hull",*COMMON,"fit_coupon"]]
    for stl in models:
        path=work/(stl.stem+".gcode")
        support = stl.stem == "rudder_arm"
        cmd=[args.slicer.resolve(),"--export-gcode","--load",ROOT/"cubicon-estimate.ini",
             "--center","120,95","--threads","4","--support-material" if support else "--no-support-material",
             "--output",path,stl]
        with (work/(stl.stem+".log")).open("w") as log:
            subprocess.run(cmd,stdout=log,stderr=log,check=True)
        row,center=statistics(path)
        row.extend(assembled_center(stl,center,centers[stl.stem]) if stl.stem in centers else ["","",""])
        rows.append(row)
        print(rows[-1],flush=True)
    with (OUT/"slice.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.writer(f)
        writer.writerow(["part","seconds","part_g","with_support_brim_g","xmin","ymin","xmax","ymax",
                         "cg_x_mm","cg_y_mm","cg_z_mm"])
        writer.writerows(rows)
