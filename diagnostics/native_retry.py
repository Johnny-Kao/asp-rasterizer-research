import os, pathlib, subprocess, json, time
import numpy as np
import rasterio
from rasterio.transform import from_origin
from pyproj import Transformer

out=pathlib.Path("results")
out.mkdir(exist_ok=True)
exe=os.environ["POINT2DEM"]
# Synthetic polar-stereographic regular point cloud, stored as Cartesian ECEF XYZ.
# Varied heights ensure missing contributors cannot cancel in the weighted mean.
n=72
r,c=np.mgrid[:n,:n]
x=500000+c*10.
y=-1200000-r*10.
z=100+25*np.sin(c*0.71)+19*np.cos(r*0.49)
xyz=Transformer.from_crs("EPSG:3031","EPSG:4978",always_xy=True).transform(x,y,z)
cloud=out/"cloud.tif"
with rasterio.open(cloud,"w",driver="GTiff",width=n,height=n,count=4,dtype="float64") as ds:
    ds.write(np.stack([*xyz,np.full_like(z,0.1)]))
def run(label,spacing,tile,radius,threads=1):
    prefix=out/label
    args=[exe,str(cloud),"-o",str(prefix),"--t_srs","+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs","--tr",str(spacing),"--tile-size",str(tile),str(tile),"--threads",str(threads),"--rounding-error","0","--search-radius-factor",str(radius)]
    started=time.monotonic()
    with open(str(prefix)+".txt","w") as log:
        result=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,timeout=300)
    if result.returncode:
        print(pathlib.Path(str(prefix)+".txt").read_text(errors="replace")[-8000:],flush=True)
        raise RuntimeError(f"{label}: point2dem exit {result.returncode}")
    path=str(prefix)+"-DEM.tif"
    with rasterio.open(path) as ds:
        return dict(label=label, data=ds.read(1,masked=True), transform=tuple(ds.transform), crs=str(ds.crs), shape=ds.shape, blocks=ds.block_shapes, elapsed_s=time.monotonic()-started)
def compare(a,b):
    assert a["shape"]==b["shape"] and a["transform"]==b["transform"] and a["crs"]==b["crs"],(a["label"],b["label"])
    m1=np.ma.getmaskarray(a["data"]);m2=np.ma.getmaskarray(b["data"])
    v=~(m1|m2);d=np.abs(a["data"].data[v].astype("float64")-b["data"].data[v])
    assert d.size>0
    return dict(left=a["label"],right=b["label"],valid=int(d.size),mask_mismatch=int(np.count_nonzero(m1!=m2)),different_gt_1e_5=int(np.count_nonzero(d>1e-5)),max_abs=float(d.max()),mean_abs=float(d.mean()))
cases=[]
comparisons=[]
# Start with conventional 10 m native resolution, before oversampling.
for spacing,radius in [(10,0),(1,10),(1,0)]:
    group=[run(f"s{spacing}-r{radius}-t{tile}-j{threads}",spacing,tile,radius,threads) for tile,threads in [(64,1),(256,1),(512,1),(256,4)]]
    cases.extend([{k:v for k,v in a.items() if k!="data"} for a in group])
    comparisons.extend(compare(group[1],a) for a in [group[0],group[2],group[3]])
report=dict(scope="native daily binary; synthetic Antarctic projected coordinates, not observational data",cases=cases,comparisons=comparisons)
(out/"native.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
# Differences are research observations, not infrastructure failure or fix PASS.
