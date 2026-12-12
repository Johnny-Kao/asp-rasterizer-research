"""Derive the Linux ARM build from the pinned upstream CI recipe.

Use its exact dependency layout and flags, but build only the point2dem
target. Pin dependency revisions and asset digests; no upstream writes.
"""
import sys
from pathlib import Path
root=Path(sys.argv[1])
s=(root/".github/workflows/build_test_linux_arm.sh").read_text()
pre,rest=s.split("# Run the VisionWorkbench unit tests.",1)
build="# Build StereoPipeline"+rest.split("# Build StereoPipeline",1)[1].split("echo Building StereoPipeline",1)[0]
s=pre+build
def change(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new,1)
change("#!/bin/bash","#!/bin/bash\nset -e -o pipefail")
change("fetch_tarball ${bbUrl}/asp_deps_p2.tar.gz   asp_deps_p2.tar.gz   optional  # may not exist (single part)","# Pinned release has exactly one dependency part.")
change("fetch_tarball ${bbUrl}/python_isis10.tar.gz python_isis10.tar.gz required",
       "fetch_tarball ${bbUrl}/python_isis10.tar.gz python_isis10.tar.gz required\n"
       "echo 'ceb298f9a75951d11e7e169d4a4f781ef766feb60f5ade246d81d995c4910d1b  asp_deps_p1.tar.gz' | sha256sum -c -\n"
       "echo '3874b78f20f12720109d0ed2bba8258be7539ca9cf2d536f78f4f729dacb56fe  python_isis10.tar.gz' | sha256sum -c -")
change("cd libelas\n","cd libelas\ngit checkout --detach 7e9801b97690423b7b413507ff7dca44b7e3fb43\n")
change("cd visionworkbench\n","cd visionworkbench\ngit checkout --detach 505d246e4141109853567f2d5d4cb627a96b1e2c\n")
change("make -j$(nproc)\n","make -j2\n")
change("make -j$(nproc) install > /dev/null 2>&1\nout_build_vw=$(pwd)/output_build_vw.txt\nmake install > $out_build_vw 2>&1\ntail -n 500 $out_build_vw",
       "make -j2 install 2>&1 | tee \"$RUNNER_TEMP/cf01-vw-build.log\"")
s+="""
echo Building instrumented point2dem only
make -j2 point2dem 2>&1 | tee "$RUNNER_TEMP/cf01-asp-build.log"
point2dem="$PWD/src/asp/Tools/point2dem"
test -x "$point2dem"
echo "POINT2DEM=$point2dem" >> "$GITHUB_ENV"
echo "ASP_LIBS=$installDir/lib" >> "$GITHUB_ENV"
echo "ASP_DEPS=$envPath" >> "$GITHUB_ENV"
df -h .
"""
(root/"cf01-build.sh").write_text(s)
