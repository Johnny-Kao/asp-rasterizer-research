"""Adapt the pinned official Linux ARM build script to build just point2dem."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
source=root/".github/workflows/build_test_linux_arm.sh"
s=source.read_text()
def once(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new,1)
once('fetch_tarball ${bbUrl}/asp_deps_p2.tar.gz   asp_deps_p2.tar.gz   optional  # may not exist (single part)', '# Pinned dependency release has a single asp_deps part.')
once('fetch_tarball ${bbUrl}/python_isis10.tar.gz python_isis10.tar.gz required', '''fetch_tarball ${bbUrl}/python_isis10.tar.gz python_isis10.tar.gz required
echo "ceb298f9a75951d11e7e169d4a4f781ef766feb60f5ade246d81d995c4910d1b  asp_deps_p1.tar.gz" | sha256sum -c -
echo "3874b78f20f12720109d0ed2bba8258be7539ca9cf2d536f78f4f729dacb56fe  python_isis10.tar.gz" | sha256sum -c -
''')
for url,folder,sha in [
    ("https://github.com/NeoGeographyToolkit/libelas.git","libelas","7e9801b97690423b7b413507ff7dca44b7e3fb43"),
    ("https://github.com/visionworkbench/visionworkbench.git","visionworkbench","505d246e4141109853567f2d5d4cb627a96b1e2c")]:
    once("git clone "+url, f"git init {folder}\ngit -C {folder} fetch --depth 1 {url} {sha}\ngit -C {folder} checkout --detach FETCH_HEAD\ngit -C {folder} rev-parse HEAD")
once('make -j$(nproc)\nans=$?', 'make -j2\nans=$?')
i=s.index('echo Building VisionWorkbench')
j=s.index('# Build StereoPipeline',i)
s=s[:i]+'''echo Building VisionWorkbench
mkdir -p "$baseDir/results"
"$envPath/bin/cmake" --build . --parallel 2 --target install > "$baseDir/results/build-vw.txt" 2>&1 || { tail -n 120 "$baseDir/results/build-vw.txt"; exit 1; }
'''+s[j:]
s=s[:s.index('echo Building StereoPipeline')]+'''echo Building instrumented point2dem
"$envPath/bin/cmake" --build . --parallel 2 --target point2dem > "$baseDir/results/build-asp.txt" 2>&1 || { tail -n 120 "$baseDir/results/build-asp.txt"; exit 1; }
test -x "$aspRepoDir/build/src/asp/Tools/point2dem"
echo "POINT2DEM=$aspRepoDir/build/src/asp/Tools/point2dem" >> "$GITHUB_ENV"
echo "ASP_ENV_PATH=$envPath" >> "$GITHUB_ENV"
echo "ASP_PROFILE_LIBS=$installDir/lib:$envPath/lib" >> "$GITHUB_ENV"
df -h "$baseDir"
'''
(root/"cf01-build.sh").write_text(s)
