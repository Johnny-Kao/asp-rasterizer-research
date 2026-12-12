"""Instrument the pinned upstream rasterizer, without changing its decisions."""
import pathlib, sys
p=pathlib.Path(sys.argv[1])/"src/asp/Core/OrthoRasterizer.cc"
s=p.read_text()
def once(a,b):
    global s
    assert s.count(a)==1, (a,s.count(a))
    s=s.replace(a,b,1)
once("namespace asp{", """#include <atomic>
#include <ctime>
#include <cstdlib>
#include <iostream>

namespace {
using U64 = unsigned long long;
U64 cf01_cpu_ns() {
  struct timespec t{};
  if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t) != 0) std::abort();
  return U64(t.tv_sec)*1000000000ULL + U64(t.tv_nsec);
}
struct CF01Stats {
  std::atomic<U64> calls{0}, boxes{0}, hits{0}, scan_ns{0}, raster_ns{0};
  ~CF01Stats() {
    std::cerr << "CF01_PROFILE calls=" << calls.load()
              << " boxes=" << boxes.load() << " hits=" << hits.load()
              << " scan_group_cpu_ns=" << scan_ns.load()
              << " raster_cpu_ns=" << raster_ns.load() << std::endl;
  }
} cf01;
struct CF01RasterTimer {
  U64 start = cf01_cpu_ns();
  ~CF01RasterTimer() { cf01.raster_ns.fetch_add(cf01_cpu_ns()-start, std::memory_order_relaxed); }
};
}

namespace asp{""")
once("OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {","OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {\n    CF01RasterTimer cf01_raster_timer;")
once("    BlockMapType blocks_map;\n    for (BBoxPair const& boundary : m_point_image_boundaries) {","""    BlockMapType blocks_map;
    U64 cf01_hits = 0;
    const U64 cf01_start = cf01_cpu_ns();
    for (BBoxPair const& boundary : m_point_image_boundaries) {""")
once("      BBox2i pc_block = boundary.second;","      ++cf01_hits;\n      BBox2i pc_block = boundary.second;")
once("    if (blocks_map.empty()) {","""    cf01.scan_ns.fetch_add(cf01_cpu_ns()-cf01_start, std::memory_order_relaxed);
    cf01.boxes.fetch_add(m_point_image_boundaries.size(), std::memory_order_relaxed);
    cf01.hits.fetch_add(cf01_hits, std::memory_order_relaxed);
    cf01.calls.fetch_add(1, std::memory_order_relaxed);
    if (blocks_map.empty()) {""")
p.write_text(s)
