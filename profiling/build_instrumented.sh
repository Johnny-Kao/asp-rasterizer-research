#!/usr/bin/env bash
set -eo pipefail
root="$PWD"
work="$RUNNER_TEMP/cf01-build"
mkdir -p "$work"
cd "$work"
git clone --no-checkout https://github.com/NeoGeographyToolkit/StereoPipeline.git StereoPipeline
git -C StereoPipeline checkout --detach f028d112ae32cc4643f568c136fd4e779d1f54f5
git clone --no-checkout https://github.com/visionworkbench/visionworkbench.git visionworkbench
git -C visionworkbench checkout --detach 505d246e4141109853567f2d5d4cb627a96b1e2c
git clone --no-checkout https://github.com/NeoGeographyToolkit/libelas.git libelas
git -C libelas checkout --detach 7e9801b97690423b7b413507ff7dca44b7e3fb43
/usr/bin/python3 "$root/profiling/instrument.py" "$work/StereoPipeline"
git -C StereoPipeline diff --stat
# Exact official upstream ARM dependency archive; verify published digest.
deps="$work/asp_deps"
curl -fL --retry 3 https://github.com/NeoGeographyToolkit/BinaryBuilder/releases/download/asp_deps_linux_arm_v1/asp_deps_p1.tar.gz -o deps.tar.gz
echo 'ceb298f9a75951d11e7e169d4a4f781ef766feb60f5ade246d81d995c4910d1b  deps.tar.gz' | sha256sum -c -
mkdir "$deps"
tar -xzf deps.tar.gz -C "$deps"
rm deps.tar.gz
find "$deps" -name '._*' -delete
"$deps/bin/conda-unpack"
export PATH="$deps/bin:$PATH"
source "$deps/bin/activate"
cc="$deps/bin/aarch64-conda-linux-gnu-gcc"
cxx="$deps/bin/aarch64-conda-linux-gnu-g++"
install="$work/install"
cm="$deps/bin/cmake"
lf="-Wl,--allow-shlib-undefined -lfmt -lm -L$deps/lib"
flags=(-DASP_DEPS_DIR="$deps" -DCMAKE_INSTALL_PREFIX="$install" -DCMAKE_C_COMPILER="$cc" -DCMAKE_CXX_COMPILER="$cxx" -DCMAKE_SHARED_LINKER_FLAGS="$lf" -DCMAKE_EXE_LINKER_FLAGS="$lf")
"$cm" -S libelas -B libelas/build -DTIFF_LIBRARY_RELEASE="$deps/lib/libtiff.so" -DTIFF_INCLUDE_DIR="$deps/include" -DCMAKE_C_COMPILER="$cc" -DCMAKE_CXX_COMPILER="$cxx" -DCMAKE_CXX_FLAGS="-I$deps/include"
"$cm" --build libelas/build --parallel 2
mkdir -p "$deps/plugins/stereo/elas/bin"
cp libelas/build/elas "$deps/plugins/stereo/elas/bin/elas"
"$cm" -S visionworkbench -B visionworkbench/build "${flags[@]}"
"$cm" --build visionworkbench/build --target install --parallel 2
"$cm" -S StereoPipeline -B StereoPipeline/build "${flags[@]}" -DVISIONWORKBENCH_INSTALL_DIR="$install"
"$cm" --build StereoPipeline/build --target point2dem --parallel 2
exe=$(find "$work/StereoPipeline/build" -type f -name point2dem -executable -print -quit)
test -n "$exe"
# Keep the bundled C++/GDAL runtime separate from the system Python GIS stack.
wrapper="$work/point2dem-profile"
{
  printf '#!/usr/bin/env bash\n'
  printf 'export LD_LIBRARY_PATH=%q\n' "$install/lib:$deps/lib"
  printf 'export ISISROOT=%q\n' "$deps"
  printf 'export PROJ_DATA=%q\n' "$deps/share/proj"
  printf 'export PROJ_LIB=%q\n' "$deps/share/proj"
  printf 'export GDAL_DATA=%q\n' "$deps/share/gdal"
  printf 'exec %q "$@"\n' "$exe"
} > "$wrapper"
chmod +x "$wrapper"
echo "POINT2DEM=$wrapper" >> "$GITHUB_ENV"
