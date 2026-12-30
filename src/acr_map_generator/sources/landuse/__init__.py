"""Land use providers: the outlines of fields, meadows, forest, yards and wetland around a stage, as a topographic map
has them (kind "landuse"; process/landuse.py fetches them, process/ground_classes.py makes the ground's classes). Not
"landcover": that kind is a raster of codes the scenery step tells a tree's kind by.

A country whose data comes from a WFS is a short module: its layers, their classes, licence and area (wfs.py)."""

from . import estonia_etak, france_ign, spain_siose  # noqa: F401
