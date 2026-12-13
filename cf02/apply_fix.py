"""Apply only the CF-02 halo correction to the pinned ASP source."""
from pathlib import Path
import sys

p = Path(sys.argv[1]) / "src/asp/Core/OrthoRasterizer.cc"
s = p.read_text()
old = """    BBox2i outbox = bbox;

    // bugfix, ensure we see enough beyond current tile
    outbox.expand((int)ceil(std::max(m_search_radius_factor, 5.0)));

    // Used to find which points to add are within range
    BBox3 local_3d_bbox = pixel_to_point_bbox(outbox);

    ImageView<double> d_buffer, weights;

"""
anchor = """    asp::Point2Grid point2grid(outbox.width(),
"""
new = """    // Cover the effective search radius, including the default radius when
    // the output DEM is finer than the estimated point spacing.
    double radius_factor = m_search_radius_factor > 0.0 ?
      m_search_radius_factor : search_radius / m_spacing;
    BBox2i outbox = bbox;
    outbox.expand((int)ceil(std::max(radius_factor, 5.0)));

    BBox3 local_3d_bbox = pixel_to_point_bbox(outbox);
    ImageView<double> d_buffer, weights;
"""
assert s.count(old) == 1 and s.count(anchor) == 1
s = s.replace(old, "", 1).replace(anchor, new + anchor, 1)
p.write_text(s)
