"""Measured LiDAR XYZ must reach the physical road mesh without synthetic relief or planar flattening."""

import numpy as np

from acr_map_generator.core.raster import PointCloudSurface
from acr_map_generator.export.terrain_mesh import Frame, ZONES_LIGHT, build_tiles


class FlatGround:
    """Small DTM fixture, deliberately different from the LiDAR surface."""

    bounds = (0.0, 0.0, 100.0, 100.0)
    res = 0.5

    def sample(self, x, y):
        shape = np.broadcast(np.asarray(x), np.asarray(y)).shape
        return np.full(shape, 45.0)


def _measured_surface(path):
    # A synthetic test fixture only: the production code never creates this pattern. Each height is stored as an
    # observed XYZ sample and the TIN may only interpolate between those samples.
    e, n = np.meshgrid(np.arange(10.0, 90.5, 0.5), np.arange(44.0, 56.5, 0.5))
    z = 50.0 + 0.08 * np.sin(2 * np.pi * e / 3.0) + 0.05 * np.cos(2 * np.pi * n / 2.0)
    np.savez_compressed(path, x=e.ravel(), y=n.ravel(), z=z.ravel())
    return PointCloudSurface({(0, 0): path})


def test_pointcloud_tin_interpolates_measured_points_and_does_not_bridge_large_gaps(tmp_path):
    path = tmp_path / "surface_0_0.npz"
    e1, n1 = np.meshgrid(np.arange(10.0, 15.5, 0.5), np.arange(10.0, 15.5, 0.5))
    e2, n2 = np.meshgrid(np.arange(25.0, 30.5, 0.5), np.arange(10.0, 15.5, 0.5))
    e, n = np.r_[e1.ravel(), e2.ravel()], np.r_[n1.ravel(), n2.ravel()]
    z = 100.0 + 0.03 * e - 0.02 * n
    np.savez_compressed(path, x=e, y=n, z=z)
    surface = PointCloudSurface({(0, 0): path})

    # Measured vertices are reproduced exactly; a point in the 10 m gap has no supported triangle and remains NaN.
    observed = surface.sample(e, n)
    valid = np.isfinite(observed)
    assert valid.mean() > 0.99  # the isolated outermost hull vertex may be unsupported by a valid short-edge triangle
    assert np.allclose(observed[valid], z[valid], atol=1e-8)
    assert np.isnan(surface.sample(np.array([20.0]), np.array([12.5]))[0])


def test_measured_lidar_relief_reaches_the_road_mesh_and_is_not_flattened(tmp_path):
    lidar = _measured_surface(tmp_path / "road_xyz.npz")
    centreline = np.column_stack([np.arange(20.0, 80.1, 2.0), np.full(31, -50.0)])

    tiles = build_tiles(
        FlatGround(),
        Frame(0.0, 0.0),
        centreline,
        3.0,
        "asphalt",
        z_corr=np.zeros(len(centreline)),
        lidar_surface=lidar,
        verbose=False,
        zones=ZONES_LIGHT,
    )

    road_vertices = []
    for tile in tiles:
        road_triangles = [tri for name, tri in tile.materials.items() if name.startswith("road_") and len(tri)]
        if road_triangles:
            used = np.unique(np.vstack(road_triangles).ravel())
            points = tile.positions[used]
            on_test_road = (
                (points[:, 0] > 22.0)
                & (points[:, 0] < 78.0)
                & (np.abs(points[:, 1] + 50.0) < 3.01)
            )
            road_vertices.append(points[on_test_road])
    points = np.vstack(road_vertices)

    # The exported road heights must equal the TIN's measured/interpolated values, not the deliberately flat 45 m DTM.
    expected = lidar.sample(points[:, 0], -points[:, 1])
    assert np.allclose(points[:, 2], expected, atol=1e-7)
    assert np.ptp(points[:, 2]) > 0.15

    # 6 m road, sampled at no more than 0.5 m across (13 rows at each longitudinal sample).
    one_cross_section = points[np.isclose(points[:, 0], 40.0)]
    assert len(np.unique(np.round(one_cross_section[:, 1], 4))) >= 13


def test_explicit_road_and_bridge_classes_take_priority_over_ground_at_same_xy(tmp_path):
    path = tmp_path / "overlap_xyz.npz"
    e, n = np.meshgrid(np.arange(10.0, 15.5, 0.5), np.arange(10.0, 15.5, 0.5))
    plan_x, plan_y = e.ravel(), n.ravel()
    x = np.r_[plan_x, plan_x]
    y = np.r_[plan_y, plan_y]
    z = np.r_[np.full(len(plan_x), 50.0), np.full(len(plan_x), 52.0), np.full(len(plan_x), 55.0)]
    classification = np.r_[
        np.full(len(plan_x), 2, np.uint8),
        np.full(len(plan_x), 11, np.uint8),
        np.full(len(plan_x), 17, np.uint8),
    ]
    np.savez_compressed(path, x=np.tile(plan_x, 3), y=np.tile(plan_y, 3), z=z, classification=classification)
    surface = PointCloudSurface({(0, 0): path})

    # At identical XY, the explicit bridge-deck return wins; ground, road and bridge elevations are never averaged.
    assert np.allclose(surface.sample(np.array([12.0, 13.0]), np.array([12.0, 13.0])), [55.0, 55.0])

    road_path = tmp_path / "road_xyz.npz"
    np.savez_compressed(
        road_path,
        x=np.tile(plan_x, 2),
        y=np.tile(plan_y, 2),
        z=np.r_[np.full(len(plan_x), 50.0), np.full(len(plan_x), 52.0)],
        classification=np.r_[np.full(len(plan_x), 2, np.uint8), np.full(len(plan_x), 11, np.uint8)],
    )
    road_surface = PointCloudSurface({(0, 0): road_path})
    assert np.allclose(road_surface.sample(np.array([12.0]), np.array([12.0])), [52.0])
