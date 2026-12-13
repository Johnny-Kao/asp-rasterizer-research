"""CF-02 native baseline/candidate regression; one build at a time."""
import os, pathlib, subprocess, json, time, sys, hashlib
import numpy as np
import rasterio
from pyproj import Transformer

mode=sys.argv[1]
assert mode in ("baseline","candidate")
out=pathlib.Path("results") / mode
out.mkdir(parents=True,exist_ok=True)
env=os.environ.copy()
deps=env["ASP_ENV_PATH"]
env.update(LD_LIBRARY_PATH=env["ASP_PROFILE_LIBS"]+":"+env.get("LD_LIBRARY_PATH",""),ISISROOT=deps,PROJ_DATA=deps+"/share/proj",PROJ_LIB=deps+"/share/proj",GDAL_DATA=deps+"/share/gdal")
exe=os.environ["POINT2DEM"]
n=72
r,c=np.mgrid[:n,:n]
x=500000+c*10.
y=-1200000-r*10.
z=100+25*np.sin(c*0.71)+19*np.cos(r*0.49)
xyz=Transformer.from_crs("EPSG:3031","EPSG:4978",always_xy=True).transform(x,y,z)
cloud=out/"cloud.tif"
with rasterio.open(cloud,"w",driver="GTiff",width=n,height=n,count=4,dtype="float64") as ds:
    ds.write(np.stack([*xyz,np.full_like(z,0.1)]))

def run(label,spacing,radius,shift,threads=1,filter_name="weighted_average",tap=True):
    prefix=out/label
    xmin=500020+shift
    ymax=-1200020-shift
    xmax=xmin+600
    ymin=ymax-600
    args=[exe,str(cloud),"-o",str(prefix),"--t_srs","+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs","--tr",str(spacing),"--tile-size","256","256","--threads",str(threads),"--rounding-error","0","--search-radius-factor",str(radius),"--filter",filter_name,"--t_projwin",str(xmin),str(ymin),str(xmax),str(ymax)]
    if tap:
        args.append("--gdal-tap")
    start=time.monotonic()
    with open(str(prefix)+".txt","w") as log:
        result=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,timeout=300,env=env)
    if result.returncode:
        print(pathlib.Path(str(prefix)+".txt").read_text(errors="replace")[-10000:],flush=True)
        raise RuntimeError(f"{label}: point2dem exit {result.returncode}")
    suffix="-DEM.tif" if filter_name=="weighted_average" else "-"+filter_name+"-DEM.tif"
    with rasterio.open(str(prefix)+suffix) as ds:
        if tap:
            assert ds.shape==(round(600/spacing),round(600/spacing)),(label,ds.shape)
            assert np.allclose(tuple(ds.bounds),(xmin,ymin,xmax,ymax),rtol=0,atol=1e-6),(label,ds.bounds)
        assert abs(ds.transform.a-spacing)<1e-9 and abs(ds.transform.e+spacing)<1e-9
        return dict(label=label,data=ds.read(1,masked=True),transform=ds.transform,crs=ds.crs,shape=ds.shape,elapsed_s=time.monotonic()-start,shift=shift,filename=str(prefix)+suffix)

def compare(a,b):
    assert a["crs"]==b["crs"]
    ta,tb=a["transform"],b["transform"]
    s=ta.a
    dc=int(round((tb.c-ta.c)/s));dr=int(round((ta.f-tb.f)/s))
    assert abs((tb.c-ta.c)-dc*s)<1e-7 and abs((ta.f-tb.f)-dr*s)<1e-7
    assert 0<=dr<a["shape"][0] and 0<=dc<a["shape"][1]
    # Exclude outer window margins, not internal tile seams.
    margin=int(np.ceil(20/s))
    h=min(a["shape"][0]-dr,b["shape"][0]);w=min(a["shape"][1]-dc,b["shape"][1])
    aa=a["data"][dr+margin:dr+h-margin,dc+margin:dc+w-margin]
    bb=b["data"][margin:h-margin,margin:w-margin]
    assert aa.shape==bb.shape and aa.size>0
    ma=np.ma.getmaskarray(aa);mb=np.ma.getmaskarray(bb)
    finite_a=np.isfinite(aa.data);finite_b=np.isfinite(bb.data)
    assert not np.any((~(ma|mb)) & (finite_a!=finite_b)), (a["label"],b["label"],"finite mismatch")
    v=~(ma|mb)&finite_a&finite_b
    d=np.zeros(aa.shape,dtype=np.float64)
    d[v]=np.abs(aa.data[v].astype(np.float64)-bb.data[v].astype(np.float64))
    rr,cc=np.indices(aa.shape)
    ar=rr+dr+margin;ac=cc+dc+margin;br=rr+margin;bc=cc+margin
    def seam_dist(i):
        # distance to either side of an internal 256-pixel boundary
        return np.minimum(i%256,255-i%256)
    dist=np.minimum.reduce([seam_dist(ar),seam_dist(ac),seam_dist(br),seam_dist(bc)])
    near=dist<=12
    changed=(d>1e-5)&v
    assert np.any(v)
    stats=dict(left=a["label"],right=b["label"],offset_pixels=[dr,dc],interior_valid=int(v.sum()),mask_mismatch=int(np.count_nonzero(ma!=mb)),different_gt_1e_5=int(changed.sum()),max_abs=float(d[v].max()),mean_abs=float(d[v].mean()),near_seam_valid=int((near&v).sum()),near_seam_changed=int((near&changed).sum()),far_from_seam_changed=int((~near&changed).sum()))
    if changed.any():
        idx=np.unravel_index(np.argmax(d),d.shape)
        stats["max_difference_example"]={"x":float(ta.c+(ac[idx]+0.5)*s),"y":float(ta.f-(ar[idx]+0.5)*s),"left_height":float(aa.data[idx]),"right_height":float(bb.data[idx]),"left_tile_local":[int(ar[idx]%256),int(ac[idx]%256)],"right_tile_local":[int(br[idx]%256),int(bc[idx]%256)]}
    return stats


def read_result(meta):
    with rasterio.open(meta["filename"]) as ds:
        return dict(meta,data=ds.read(1,masked=True),transform=ds.transform,crs=ds.crs,shape=ds.shape)

def full_compare(a,b):
    assert a["shape"]==b["shape"] and a["transform"]==b["transform"] and a["crs"]==b["crs"], (a["label"],a["shape"],b["shape"],a["transform"],b["transform"],a["crs"],b["crs"])
    ma=np.ma.getmaskarray(a["data"]);mb=np.ma.getmaskarray(b["data"])
    assert np.array_equal(ma,mb),(a["label"],"mask mismatch")
    aa=a["data"].data[~ma];bb=b["data"].data[~mb]
    assert np.array_equal(aa,bb,equal_nan=True),(a["label"],"unchanged control mismatch")

def unchanged(r):
    return r["mask_mismatch"]==0 and r["different_gt_1e_5"]==0 and r["max_abs"]<=1e-5

# The original 4 groups are kept intact. Additional cases cover the threshold,
# negative/default radius, filter semantics, no-tap, and four-thread execution.
groups=[
    ("normal",10,0,"weighted_average",True,[0,30,60],True),
    ("small-explicit",1,3,"weighted_average",True,[0,32,64],True),
    ("large-explicit",1,10,"weighted_average",True,[0,32,64],True),
    ("fractional-explicit",1,7.5,"weighted_average",True,[0,32],True),
    ("below-threshold",2.5,0,"weighted_average",True,[0,30,60],True),
    ("threshold",2,0,"weighted_average",True,[0,32],False),
    ("default",1,0,"weighted_average",True,[0,32,64],False),
    ("negative-default",1,-1,"weighted_average",True,[0,32],False),
    ("no-tap",1,0,"weighted_average",False,[0,32],False),
]
for name in ["mean","count","min","max","median","nmad","stddev","80-pct"]:
    groups.append(("filter-"+name,1,0,name,True,[0,32],False))
cases=[];comparisons=[];control_labels=[];by_label={}
for group,spacing,radius,filter_name,tap,shifts,control in groups:
    items=[run(f"{group}-shift{shift}",spacing,radius,shift,filter_name=filter_name,tap=tap) for shift in shifts]
    if group=="default":
        items.append(run("default-shift0-j4",spacing,radius,0,threads=4,filter_name=filter_name,tap=tap))
    for item in items:
        by_label[item["label"]]=item
        cases.append({k:(tuple(v) if k=="transform" else str(v) if k=="crs" else v) for k,v in item.items() if k!="data"})
        if control:
            control_labels.append(item["label"])
    for item in items[1:]:
        comparison=compare(items[0],item)
        comparison["group"]=group
        comparisons.append(comparison)
        print(json.dumps(comparison),flush=True)
        if control or mode=="candidate":
            assert unchanged(comparison),comparison

# The default radius is the interquartile mean of subblock bbox widths
# divided by subblock size, not the nominal point-to-point spacing.
# A full 16-point row spans 15 intervals of 10 m; the partial edge blocks
# fall outside the middle 25%-75% of samples for this 72x72 fixture.
# Derive the oracle radius from the fixture geometry, and independently
# verify that the native run reports the expected estimated spacing.
oracle_radius=15.0*10.0/16.0
import re
oracle=[]
for label in ["filter-count-shift0","filter-count-shift32"]:
    item=by_label[label];t=item["transform"];a=item["data"]
    log=(out/(label+".txt")).read_text()
    reported=re.search(r"auto-estimated grid size of (\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)",log)
    assert reported and abs(float(reported.group(1))-oracle_radius)<1e-6, (label,reported)
    assert oracle_radius>5.0
    for row in [100,254,255,256,257,510,511,512,513]:
        for col in [100,254,255,256,257,510,511,512,513]:
            px=t.c+(col+0.5)*t.a;py=t.f+(row+0.5)*t.e
            dist2=(x-px)**2+(y-py)**2
            assert np.min(np.abs(dist2-oracle_radius**2))>0.01
            expected=int(np.count_nonzero(dist2<=oracle_radius**2))
            observed=float(a.data[row,col])
            oracle.append({"label":label,"row":row,"col":col,"expected":expected,"observed":observed})
assert len(oracle)==162
oracle_fail=sum(o["expected"]!=o["observed"] for o in oracle)
print("CF02_COUNT_ORACLE",mode,"fail",oracle_fail,"total",len(oracle),flush=True)
report=dict(mode=mode,scope="pinned native source, synthetic polar point cloud",fixture_sha256=hashlib.sha256(cloud.read_bytes()).hexdigest(),cases=cases,comparisons=comparisons,oracle_radius=oracle_radius,oracle=oracle,oracle_fail=oracle_fail,control_labels=control_labels)
(out/"report.json").write_text(json.dumps(report,indent=2))
if mode=="baseline":
    original=[r for r in comparisons if r["group"]=="default" and r["offset_pixels"]!=[0,0]]
    assert len(original)==2 and all(r["different_gt_1e_5"]>0 for r in original),original
    assert oracle_fail>0,"count oracle must detect baseline defect"
else:
    old=json.loads(pathlib.Path("results/baseline/report.json").read_text())
    assert old["fixture_sha256"]==report["fixture_sha256"]
    assert oracle_fail==0,"candidate neighbor counts must agree with independent oracle"
    previous={m["label"]:m for m in old["cases"]}
    for label in control_labels:
        full_compare(read_result(previous[label]),by_label[label])
    # No changes in the scientific outputs for controls, including full windows.
    print("CF02_UNCHANGED_CONTROLS",len(control_labels),flush=True)
print("CF02_REGRESSION_COMPLETE",mode,"runs",len(cases),"comparisons",len(comparisons),flush=True)
