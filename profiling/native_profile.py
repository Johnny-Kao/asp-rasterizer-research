"""Native point2dem materiality benchmark, no candidate optimization."""
import json,os,pathlib,re,subprocess,time
import numpy as np
import rasterio
from rasterio.windows import Window
from pyproj import Transformer

out=pathlib.Path("results");out.mkdir(exist_ok=True)
exe=os.environ["POINT2DEM"]
instrumented=os.environ.get("INSTRUMENTED")=="1"
sizes=[int(s) for s in os.environ.get("CF_SIZES","2048,4096,8192").split(",")]
tr=Transformer.from_crs("EPSG:3031","EPSG:4978",always_xy=True)
proj="+proj=stere +lat_0=-90 +lat_ts=-71 +lon_0=0 +datum=WGS84 +units=m +no_defs"
report=[]
for n in sizes:
    cloud=out/"cloud.tif"
    # 1m organized point spacing, gently varying heights, no artificial overlap.
    # Write strips to avoid materializing the entire input in memory.
    with rasterio.open(cloud,"w",driver="GTiff",width=n,height=n,count=4,dtype="float64",
                       tiled=True,blockxsize=256,blockysize=256,BIGTIFF="YES") as ds:
        for r in range(0,n,128):
            rr,cc=np.mgrid[r:min(r+128,n),:n]
            z=100+15*np.sin(cc/100)+12*np.cos(rr/150)
            xyz=tr.transform(500000.+cc,-1200000.-rr,z)
            ds.write(np.stack([*xyz,np.full_like(z,0.1)]),window=Window(0,r,n,rr.shape[0]))
    # Default grid multiplier (usually ~4m); and explicit 1m grid.
    # One thread for valid additive time attribution. Separate run for parallel scaling.
    cases=[("default",1),("native",1)] if instrumented else [("default",1),("native",1)]
    if n==max(sizes): cases.append(("native",4))
    for mode,threads in cases:
        label=f"n{n}-{mode}-j{threads}"
        prefix=out/label
        args=[exe,str(cloud),"-o",str(prefix),"--t_srs",proj,"--tile-size","256","256","--threads",str(threads),"--rounding-error","0"]
        if mode=="native": args+=["--tr","1"]
        log=out/(label+".txt");timing=out/(label+".time")
        start=time.monotonic()
        with log.open("w") as stream:
            p=subprocess.run(["/usr/bin/time","-v","-o",str(timing),*args],stdout=stream,stderr=subprocess.STDOUT,timeout=1200)
        elapsed=time.monotonic()-start
        content=log.read_text(errors="replace")
        if p.returncode:
            print(content[-12000:],flush=True)
            raise RuntimeError(f"{label} exit {p.returncode}")
        dem=pathlib.Path(str(prefix)+"-DEM.tif")
        with rasterio.open(dem) as ds:
            result=dict(label=label,n=n,mode=mode,threads=threads,shape=ds.shape,resolution=ds.res,
                        elapsed_s=elapsed,crs=str(ds.crs),transform=tuple(ds.transform))
        mem=re.search(r"Maximum resident set size \\(kbytes\\): (\\d+)",timing.read_text())
        if mem: result["peak_rss_kib"]=int(mem.group(1))
        match=re.search(r"CF01_PROFILE tiles=(\\d+) checks=(\\d+) candidates=(\\d+) scan_ns=(\\d+) render_ns=(\\d+)",content)
        if instrumented:
            assert match,content[-3000:]
            vals=list(map(int,match.groups()))
            result.update(dict(zip(["tiles","checks","candidates","scan_ns","render_ns"],vals)))
            assert vals[0]>0 and vals[1]>0 and 0<=vals[2]<=vals[1] and 0<=vals[3]<=vals[4]
            result["scan_fraction_render"]=vals[3]/vals[4]
            if threads==1: result["scan_fraction_wall"]=vals[3]/1e9/elapsed
        print(json.dumps(result),flush=True)
        report.append(result)
        (out/"profile.json").write_text(json.dumps(report,indent=2))
        dem.unlink()
    cloud.unlink()
