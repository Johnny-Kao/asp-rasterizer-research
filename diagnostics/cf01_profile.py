"""Native CPU materiality, not a microbenchmark or candidate-patch test."""
import json, os, pathlib, re, shutil, subprocess, time
import numpy as np
import rasterio
from rasterio.windows import Window
from pyproj import Transformer

out=pathlib.Path("results").resolve()
out.mkdir(exist_ok=True)
deps=os.environ["ASP_DEPS"]
env=os.environ.copy()
env["LD_LIBRARY_PATH"]=os.environ["ASP_LIBS"]+":"+deps+"/lib"+(":"+env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
env.update(ISISROOT=deps,PROJ_DATA=deps+"/share/proj",PROJ_LIB=deps+"/share/proj",GDAL_DATA=deps+"/share/gdal")
exe=os.environ["POINT2DEM"]
subprocess.run([exe,"--version"],env=env,check=True)
proj="+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs"
transform=Transformer.from_crs("EPSG:3031","EPSG:4978",always_xy=True)
pat=re.compile(r"CF01_PROFILE boxes=(\d+) groups=(\d+) width=(\d+) height=(\d+) selection_ns=(\d+) raster_ns=(\d+)")
summary=[]
def make_cloud(n):
    cloud=out/f"cloud-{n}.tif"
    needed=32*n*n+1024**3
    assert shutil.disk_usage(out).free>needed,"Insufficient workspace disk for cloud; large case not tested"
    with rasterio.open(cloud,"w",driver="GTiff",width=n,height=n,count=4,dtype="float64",tiled=True,blockxsize=256,blockysize=256,BIGTIFF="YES") as ds:
        for start in range(0,n,128):
            rows,cols=np.mgrid[start:min(n,start+128),:n]
            x=500000+cols*1.
            y=-1200000-rows*1.
            z=100+2*np.sin(cols*.007)+3*np.cos(rows*.005)
            xyz=transform.transform(x,y,z)
            ds.write(np.stack([*xyz,np.full_like(z,0.1)]),window=Window(0,start,n,len(rows)))
    return cloud
def run(cloud,n,spacing,threads):
    label=f"n{n}-{spacing}-j{threads}"
    prefix=out/label
    args=[exe,str(cloud),"-o",str(prefix),"--t_srs",proj,"--tile-size","256","256","--threads",str(threads),"--rounding-error","0"]
    if spacing!="default":
        args+=["--tr",spacing]
    log=out/f"{label}.txt"
    times=out/f"{label}.time"
    with log.open("w") as f:
        rc=subprocess.run(["/usr/bin/time","-f","%U %S %e %M","-o",str(times),*args],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=1800).returncode
    txt=log.read_text(errors="replace")
    if rc:
        print(txt[-12000:],flush=True)
        raise RuntimeError((label,rc))
    rows=[tuple(map(int,m.groups())) for m in pat.finditer(txt)]
    assert rows,(label,"No native instrumentation observations")
    assert all(0<=a[4]<=a[5] for a in rows)
    user,sys,wall,rss=map(float,times.read_text().split())
    select=sum(a[4] for a in rows)/1e9
    raster=sum(a[5] for a in rows)/1e9
    assert raster>0 and user+sys>0
    dem=out/f"{label}-DEM.tif"
    with rasterio.open(dem) as ds:
        shape=list(ds.shape)
        pixel_size=ds.transform.a
    report=dict(label=label,source_points=n*n,output_shape=shape,actual_spacing=pixel_size,tiles=len(rows),distinct_box_counts=sorted(set(a[0] for a in rows)),candidate_tests=sum(a[0] for a in rows),selected_groups=sum(a[1] for a in rows),selection_cpu_s=select,raster_cpu_s=raster,total_cpu_s=user+sys,selection_raster_pct=100*select/raster,selection_total_pct=100*select/(user+sys),wall_s=wall,peak_rss_kib=rss)
    summary.append(report)
    (out/"cf01-profile.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(report),flush=True)
    dem.unlink()
for n in (1024,4096,8192):
    cloud=make_cloud(n)
    for spacing,threads in [("default",1),("1",1)]+([("default",4),("1",4)] if n==4096 else []):
        run(cloud,n,spacing,threads)
    cloud.unlink()
print("Completed all 8 native materiality cases.")
