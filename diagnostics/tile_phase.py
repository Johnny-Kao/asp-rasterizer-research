"""CF-02: change internal tile phase using aligned projected windows."""
import os, pathlib, subprocess, json, time
import numpy as np
import rasterio
from pyproj import Transformer

out=pathlib.Path("results")
out.mkdir(exist_ok=True)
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

def run(label,spacing,radius,shift,threads=1):
    prefix=out/label
    xmin=500020+shift
    ymax=-1200020-shift
    xmax=xmin+600
    ymin=ymax-600
    args=[exe,str(cloud),"-o",str(prefix),"--t_srs","+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs","--tr",str(spacing),"--tile-size","256","256","--threads",str(threads),"--rounding-error","0","--search-radius-factor",str(radius),"--gdal-tap","--t_projwin",str(xmin),str(ymin),str(xmax),str(ymax)]
    start=time.monotonic()
    with open(str(prefix)+".txt","w") as log:
        result=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,timeout=300)
    if result.returncode:
        print(pathlib.Path(str(prefix)+".txt").read_text(errors="replace")[-10000:],flush=True)
        raise RuntimeError(f"{label}: point2dem exit {result.returncode}")
    with rasterio.open(str(prefix)+"-DEM.tif") as ds:
        assert ds.shape==(600//spacing,600//spacing),(label,ds.shape)
        assert np.allclose(tuple(ds.bounds),(xmin,ymin,xmax,ymax),rtol=0,atol=1e-6),(label,ds.bounds)
        assert ds.transform.a==spacing and ds.transform.e==-spacing
        return dict(label=label,data=ds.read(1,masked=True),transform=ds.transform,crs=ds.crs,shape=ds.shape,elapsed_s=time.monotonic()-start,shift=shift)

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
    v=~(ma|mb)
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

cases=[];comparisons=[]
for spacing,radius,shifts in [(10,0,[0,30,60]),(1,3,[0,32,64]),(1,10,[0,32,64]),(1,0,[0,32,64])]:
    group=[run(f"s{spacing}-r{radius}-shift{shift}",spacing,radius,shift) for shift in shifts]
    cases.extend({k:(tuple(v) if k=="transform" else str(v) if k=="crs" else v) for k,v in a.items() if k!="data"} for a in group)
    comparisons.extend(compare(group[0],a) for a in group[1:])
report={"scope":"native ASP daily binary; aligned polar projection windows change 256px compute tile phase; synthetic point cloud; no candidate patch","cases":cases,"comparisons":comparisons}
(out/"tile-phase.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
# Observed numerical divergence is baseline evidence, not infrastructure failure.
