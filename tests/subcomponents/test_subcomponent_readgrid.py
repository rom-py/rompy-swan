"""Test readgrid sub-components."""

import pytest
from pydantic import ValidationError

# Import test utilities
from test_utils.logging import get_test_logger

from rompy_swan.subcomponents.readgrid import GRIDREGULAR, READCOORD, READGRID

# Initialize logger
logger = get_test_logger(__name__)


def test_readgrid_fac():
    READGRID(grid_type="coordinates", fac=1.0)
    with pytest.raises(ValidationError):
        READGRID(grid_type="coordinates", fac=0.0)
    # A negative fac changes the sign of the values, as in the SWAN manual
    READGRID(grid_type="coordinates", fac=-1.0)


def test_readgrid_wrong_format():
    with pytest.raises(ValidationError):
        READGRID(
            grid_type="coordinates",
            format="invalid",
        )


def test_readgrid_free():
    readgrid = READGRID(
        grid_type="coordinates",
        format="free",
    )
    assert readgrid.format_repr == "FREE"


def test_readgrid_unformatted():
    readgrid = READGRID(
        grid_type="coordinates",
        format="unformatted",
    )
    assert readgrid.format_repr == "UNFORMATTED"


def test_readgrid_fixed_form():
    readgrid = READGRID(
        grid_type="coordinates",
        format="fixed",
        form="(10X,12F5.0)",
    )
    assert readgrid.format_repr == "FORMAT form='(10X,12F5.0)'"


def test_readgrid_fixed_idfm():
    with pytest.raises(ValidationError):
        READGRID(
            grid_type="coordinates",
            format="fixed",
            idfm=2,
        )
    readgrid = READGRID(
        grid_type="coordinates",
        format="fixed",
        idfm=1,
    )
    assert readgrid.format_repr == "FORMAT idfm=1"


def test_coord():
    readcoord = READCOORD(fname="grid_coords.txt")
    logger.info(readcoord.render())


def test_grid_regular():
    grid = GRIDREGULAR(
        xp=120.0,
        yp=-30.0,
        alp=0.0,
        xlen=10,
        ylen=10,
        mx=20,
        my=20,
        suffix="c",
    )
    assert grid.dx == 0.5 and grid.dy == 0.5
    assert grid.render() == (
        "xpc=120.0 ypc=-30.0 alpc=0.0 xlenc=10.0 ylenc=10.0 mxc=20 myc=20"
    )


def test_readinp_negative_fac():
    from rompy_swan.subcomponents.readgrid import READINP

    readinp = READINP(grid_type="bottom", fname1="bottom.txt", fac=-1.0)
    assert "fac=-1.0" in readinp.render()


def test_coord_renders_nhedvec():
    readcoord = READCOORD(fname="grid_coords.txt")
    assert readcoord.render() == (
        "READGRID COORDINATES fac=1.0 fname='grid_coords.txt' idla=1 nhedf=0 "
        "nhedvec=0 FREE"
    )


def test_readinp_headers_only_rendered_if_set():
    from rompy_swan.subcomponents.readgrid import READINP

    readinp = READINP(grid_type="bottom", fname1="bottom.txt")
    assert readinp.render() == (
        "READINP BOTTOM fac=1.0 fname1='bottom.txt' idla=1 nhedf=0 FREE"
    )
    readinp = READINP(grid_type="wlevel", fname1="wlevel.txt", nhedt=1)
    assert readinp.render() == (
        "READINP WLEVEL fac=1.0 fname1='wlevel.txt' idla=1 nhedf=0 nhedt=1 FREE"
    )
    readinp = READINP(grid_type="wind", fname1="wind.txt", nhedvec=1)
    assert readinp.render() == (
        "READINP WIND fac=1.0 fname1='wind.txt' idla=1 nhedf=0 nhedvec=1 FREE"
    )
    readinp = READINP(grid_type="wind", fname1="wind.txt", nhedt=1, nhedvec=0)
    assert readinp.render() == (
        "READINP WIND fac=1.0 fname1='wind.txt' idla=1 nhedf=0 nhedt=1 nhedvec=0 FREE"
    )
