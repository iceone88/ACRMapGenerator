# Physical LiDAR road surface

This change carries measured LAS/LAZ XYZ elevations into the exported road mesh. It does not create procedural bumps,
noise, or an artificial relief layer.

## Data path

1. The point-cloud processing step keeps last-return XYZ observations in the route corridor. It stores LAS classes
   2 and 8 (ground), 11 (road surface), and 17 (bridge deck) with their classification in `surface_*.npz` tiles.
2. The exporter builds a local TIN (Delaunay triangulation) from those measured points. Duplicate XY observations
   prefer explicit road/bridge classes; conflicting elevations at the same class and XY are marked ambiguous rather
   than averaged into an unmeasured height.
3. TIN triangles with an edge longer than 2 m or a vertex height jump greater than 1 m are unsupported. The mesh then
   falls back to the original terrain DTM at those locations; it does not fabricate heights across a data gap.
4. The road ribbon is sampled every 0.5 m along the route and at no more than 0.5 m across the road. Its road vertices
   use the TIN result where supported, otherwise the source DTM. The same exported terrain geometry feeds the physical
   mesh path; no normal-road Gaussian height smoothing or planar-deck projection is applied by package/Stage IR export.

## Deliberate limits

- The smoothed centreline profile remains for route-level calculations and structure detection, not as the road's
  physical height profile.
- A correction is retained only over detected bridge/culvert spans where a bare-earth DTM would otherwise show the
  terrain below the structure.
- Areas without classified point-cloud coverage use the native DTM at its source resolution. A 0.5 m mesh spacing
  cannot create sub-metre source detail from a 1 m DTM; unsupported areas are not given synthetic bumps or an
  invented higher-resolution surface.
- The 2 m edge and 1 m vertical-jump limits are conservative gap/vertical-surface guards, not a smoothing operation.

The unit tests use synthetic fixtures solely to verify that measured XYZ elevations reach the mesh unchanged, that
large data gaps remain unsupported, and that overlapping bridge-deck observations are not averaged with ground.
