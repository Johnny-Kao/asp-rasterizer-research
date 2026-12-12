"""Research-only per-tile CPU measurement of the unchanged selection algorithm."""
from pathlib import Path
import sys

root=Path(sys.argv[1])
src=root/"src/asp/Core/OrthoRasterizer.cc"
s=src.read_text()

def replace_once(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new,1)

replace_once("#include <valarray>", """#include <valarray>
#include <ctime>
#include <cstdio>
#include <cstdlib>

namespace {
long long cf01_cpu_ns() {
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t) != 0) std::abort();
    return 1000000000LL*t.tv_sec+t.tv_nsec;
}
struct CF01Profile {
    const long long start=cf01_cpu_ns();
    const size_t boxes;
    const int width, height;
    long long selection_ns=0;
    size_t groups=0;
    CF01Profile(size_t n, int w, int h): boxes(n),width(w),height(h) {}
    ~CF01Profile() {
        const long long elapsed=cf01_cpu_ns()-start;
        std::fprintf(stderr, "CF01_PROFILE boxes=%zu groups=%zu width=%d height=%d selection_ns=%lld raster_ns=%lld\\n",
                     boxes,groups,width,height,selection_ns,elapsed);
    }
};
}
""")
replace_once("OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {\n",
             "OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {\n    CF01Profile cf01(m_point_image_boundaries.size(), bbox.width(), bbox.height());\n")
replace_once("    for (BBoxPair const& boundary : m_point_image_boundaries) {",
             "    const long long cf01_selection_start = cf01_cpu_ns();\n    for (BBoxPair const& boundary : m_point_image_boundaries) {")
replace_once("    if (blocks_map.empty()) {",
             "    cf01.selection_ns = cf01_cpu_ns() - cf01_selection_start;\n    cf01.groups = blocks_map.size();\n\n    if (blocks_map.empty()) {")
src.write_text(s)
print("Instrumented unchanged selection loop:",src)
