"""CF-01 native CPU attribution; synthetic structured polar cloud, no index patch."""
import os, pathlib, subprocess, json, re, time
import numpy as np
import rasterio
from pyproj import Transformer

out=pathlib.Path("results")
out.mkdir(exist_ok=True)
env=os.environ.copy()
if "ASP_ENV_PATH" in env:
    deps=env["ASP_ENV_PATH"]
    env.update(LD_LIBRARY_PATH=env["ASP_PROFILE_LIBS"]+":"+env.get("LD_LIBRARY_PATH",""),
               ISISROOT=deps, PROJ_DATA=deps+"/share/proj", PROJ_LIB=deps+"/share/proj", GDAL_DATA=deps+"/share/gdal")
exe=env["POINT2DEM"]
proj="+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs"
transform=Transformer.from_crs("EPSG:3031","EPSG:4978",always_xy=True)
summary=[]
# 2 m organized point spacing, normal 8 m output and native 2 m output.
# Chunked generation prevents fixture creation from dominating memory.
for n in [2048,4096,8192]:
    cloud=out/"cloud.tif"
    with rasterio.open(cloud,"w",driver="GTiff",width=n,height=n,count=4,dtype="float64",
                       tiled=True,blockxsize=256,blockysize=256,BIGTIFF="YES") as ds:
        for start in range(0,n,128):
            end=min(start+128,n)
            r,c=np.mgrid[start:end,:n]
            x=500000+c*2.; y=-1200000-r*2.
            z=100+25*np.sin(c*0.017)+19*np.cos(r*0.013)
            xyz=transform.transform(x,y,z)
            ds.write(np.stack([*xyz,np.full_like(z,0.1)]),window=rasterio.windows.Window(0,start,n,end-start))
    for spacing,threads in [(8,1),(2,1)]+([(2,4)] if n==8192 else []):
        label=f"n{n}-s{spacing}-j{threads}"
        prefix=out/label
        timefile=out/(label+".time")
        args=["/usr/bin/time","-v","-o",str(timefile),exe,str(cloud),"-o",str(prefix),"--t_srs",proj,"--tr",str(spacing),"--threads",str(threads),"--tile-size","256","256","--rounding-error","0"]
        start=time.monotonic()
        print("START",label,flush=True)
        with open(str(prefix)+".txt","w") as log:
            p=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,env=env,timeout=1800)
        log=pathlib.Path(str(prefix)+".txt").read_text(errors="replace")
        if p.returncode:
            print(log[-12000:],flush=True)
            raise RuntimeError(f"{label}: exit {p.returncode}")
        line=re.search(r"CF01_PROFILE calls=(\d+) boxes=(\d+) hits=(\d+) scan_group_cpu_ns=(\d+) raster_cpu_ns=(\d+)",log)
        if not line:
            raise RuntimeError("Missing native instrumentation marker")
        calls,boxes,hits,scan_ns,raster_ns=map(int,line.groups())
        t=timefile.read_text()
        def get(key):
            return float(re.search(re.escape(key)+r":\s*([0-9.]+)",t).group(1))
        cpu=get("User time (seconds)")+get("System time (seconds)")
        rss=get("Maximum resident set size (kbytes)")
        assert calls>0 and boxes>=hits and raster_ns>=scan_ns
        with rasterio.open(str(prefix)+"-DEM.tif") as ds:
            shape=ds.shape
        result=dict(case=label,input_points=n*n,output_shape=shape,threads=threads,spacing=spacing,render_calls=calls,boxes_examined=boxes,actual_intersections=hits,mean_boxes_per_call=boxes/calls,scan_group_cpu_s=scan_ns/1e9,raster_cpu_s=raster_ns/1e9,total_cpu_s=cpu,wall_s=time.monotonic()-start,peak_rss_kib=rss,scan_group_pct_total_cpu=100*scan_ns/1e9/cpu,scan_group_pct_raster_cpu=100*scan_ns/raster_ns)
        # The measured scan includes necessary map grouping: upper bound on index benefit.
        summary.append(result)
        (out/"cf01-profile.json").write_text(json.dumps(summary,indent=2))
        print(json.dumps(result),flush=True)
        pathlib.Path(str(prefix)+"-DEM.tif").unlink()
    cloud.unlink()
print("CF01_PROFILE_COMPLETE",len(summary),flush=True)
