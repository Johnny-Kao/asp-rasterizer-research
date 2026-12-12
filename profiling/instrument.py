"""Insert profiling only into the exact upstream source (fail closed on drift)."""
import pathlib, sys
p=pathlib.Path(sys.argv[1])/"src/asp/Core/OrthoRasterizer.cc"
s=p.read_text()
def replace_once(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new,1)
replace_once("#include <valarray>", """#include <valarray>
#include <atomic>
#include <chrono>
#include <cstdio>

namespace {
using CFClock = std::chrono::steady_clock;
struct CFProfile {
  std::atomic<long long> tiles{0}, checks{0}, candidates{0}, scan_ns{0}, render_ns{0};
  ~CFProfile() {
    std::fprintf(stderr, "CF01_PROFILE tiles=%lld checks=%lld candidates=%lld scan_ns=%lld render_ns=%lld\\n",
      tiles.load(), checks.load(), candidates.load(), scan_ns.load(), render_ns.load());
  }
};
CFProfile cf_profile;
long long cf_ns(CFClock::time_point t) {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(CFClock::now()-t).count();
}
struct CFRenderTimer {
  CFClock::time_point start=CFClock::now();
  ~CFRenderTimer() { cf_profile.render_ns.fetch_add(cf_ns(start),std::memory_order_relaxed); }
};
}""")
replace_once("OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {",
"""OrthoRasterizerView::prerasterize(BBox2i const& bbox) const {
    CFRenderTimer cf_render_timer;""")
replace_once("    BlockMapType blocks_map;\n    for (BBoxPair const& boundary : m_point_image_boundaries) {",
"""    BlockMapType blocks_map;
    long long cf_candidates=0;
    auto cf_scan_start=CFClock::now();
    for (BBoxPair const& boundary : m_point_image_boundaries) {""")
replace_once("      BBox2i pc_block = boundary.second;", "      ++cf_candidates;\n      BBox2i pc_block = boundary.second;")
replace_once("    if (blocks_map.empty()) {",
"""    cf_profile.scan_ns.fetch_add(cf_ns(cf_scan_start),std::memory_order_relaxed);
    cf_profile.tiles.fetch_add(1,std::memory_order_relaxed);
    cf_profile.checks.fetch_add(m_point_image_boundaries.size(),std::memory_order_relaxed);
    cf_profile.candidates.fetch_add(cf_candidates,std::memory_order_relaxed);

    if (blocks_map.empty()) {""")
p.write_text(s)
