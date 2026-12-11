"""Test the SWAN input grid writers."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import rompy_swan.data  # noqa: F401  (registers the .swan accessor)


@pytest.fixture
def dset():
    times = pd.date_range("2023-01-01", periods=3, freq="h")
    lat = np.array([-33.0, -32.5, -32.0])
    lon = np.array([114.0, 114.5])
    u = np.ones((3, lat.size, lon.size))
    u[:, 0, 0] = np.nan
    return xr.Dataset(
        {"u10": (("time", "lat", "lon"), u), "v10": (("time", "lat", "lon"), u)},
        coords={"time": times, "lat": lat, "lon": lon},
    )


@pytest.mark.parametrize(
    ("var", "z2", "expected_readinp"),
    [
        ("WIND", "v10", "READINP WIND 1.0 'wind.grd' 3 0 1 0 FREE"),
        ("CURRENT", "v10", "READINP CURRENT 1.0 'current.grd' 3 0 1 0 FREE"),
        ("WLEVEL", None, "READINP WLEVEL 1.0 'wlevel.grd' 3 0 1 FREE"),
    ],
)
def test_inpgrid_fills_missing_values_and_formats_readinp(
    tmp_path, dset, var, z2, expected_readinp
):
    outfile = tmp_path / f"{var.lower()}.grd"
    inpgrid, readinp = dset.swan.to_inpgrid(outfile, var=var, z1="u10", z2=z2)
    assert "nan" not in outfile.read_text().lower()
    assert "EXC -99.0" in inpgrid
    assert readinp == expected_readinp

    custom_inpgrid, _ = dset.swan.to_inpgrid(
        outfile, var=var, z1="u10", z2=z2, fill_value=0.0
    )
    assert "-99.00" not in outfile.read_text()
    assert custom_inpgrid == inpgrid


def test_inpgrid_writes_rows_along_latitude(tmp_path, dset):
    """Rows are written along y even when the dataset has (time, lon, lat) order."""
    outfile = tmp_path / "wind.grd"
    dset.transpose("time", "lon", "lat").swan.to_inpgrid(outfile, z1="u10", z2="v10")
    first_block = outfile.read_text().splitlines()[1:4]
    assert [len(row.split()) for row in first_block] == [2, 2, 2]


def test_inpgrid_needs_two_times(tmp_path, dset):
    with pytest.raises(ValueError, match="at least two times"):
        dset.isel(time=[0]).swan.to_inpgrid(tmp_path / "wind.grd", z1="u10")


def test_exception_value_scaled_by_fac(tmp_path, dset):
    """SWAN compares the exception value after multiplying by fac."""
    bottom = dset.isel(time=0).rename(u10="elevation")
    inpgrid, readinp = bottom.swan.to_bottom_grid(
        tmp_path / "bottom.grd", z="elevation", fac=-1.0
    )
    assert "EXC 99.0" in inpgrid
    assert "READINP BOTTOM -1.0" in readinp


def test_inpgrid_needs_two_points_per_axis(tmp_path, dset):
    with pytest.raises(ValueError, match="increase the `buffer`"):
        dset.isel(lat=[0]).swan.to_inpgrid(tmp_path / "wind.grd", z1="u10")


def test_grid_values_are_rounded():
    from rompy_swan.grid import SwanGrid

    grid = SwanGrid(x0=114.5, y0=-32.8, dx=0.02, dy=0.02, nx=71, ny=66)
    assert grid.component.render() == (
        "xp=114.5 yp=-32.8 alp=0.0 xlen=1.4 ylen=1.3 mx=70 my=65"
    )
