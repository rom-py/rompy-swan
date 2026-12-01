"""Test inpgrid component."""

import pytest
from pydantic import ValidationError

# Import test utilities
from test_utils.logging import get_test_logger

# Initialize logger
logger = get_test_logger(__name__)

from rompy_swan.components.group import INPGRIDS
from rompy_swan.components.inpgrid import (
    CURVILINEAR,
    ICE,
    INPGRID,
    READINP,
    REGULAR,
    UNSTRUCTURED,
    WIND,
)
from rompy_swan.subcomponents.time import NONSTATIONARY
from rompy_swan.types import GridOptions


@pytest.fixture(scope="module")
def readinp():
    yield READINP(fname1="test.txt")


@pytest.fixture(scope="module")
def nonstat():
    yield NONSTATIONARY(
        tbeg="2023-01-01T00:00:00",
        tend="2023-02-01T00:00:00",
        delt="PT30M",
    )


def test_valid_inpgrid_options(readinp):
    for inpgrid in GridOptions:
        INPGRID(grid_type=inpgrid.value, readinp=readinp)
    with pytest.raises(ValidationError):
        INPGRID(grid_type="invalid", readinp=readinp)


def test_excval(readinp):
    inpgrid = INPGRID(grid_type="bottom", excval=-999, readinp=readinp)
    assert inpgrid.excval == -999.0
    assert isinstance(inpgrid.excval, float)


def test_inpgrid_nonstationary(nonstat, readinp):
    inpgrid = INPGRID(grid_type="bottom", nonstationary=nonstat, readinp=readinp)
    assert isinstance(inpgrid.nonstationary, NONSTATIONARY)
    assert inpgrid.nonstationary.suffix == "inp"


def test_inpgrid_regular(nonstat, readinp):
    inpgrid = REGULAR(
        grid_type=GridOptions.WIND,
        xpinp=0.0,
        ypinp=0.0,
        alpinp=0.0,
        mxinp=10,
        myinp=10,
        dxinp=0.1,
        dyinp=0.1,
        excval=-999.0,
        nonstationary=nonstat,
        readinp=readinp,
    )
    logger.info(inpgrid.render())


def test_inpgrid_curvilinear(nonstat, readinp):
    inpgrid = CURVILINEAR(
        grid_type=GridOptions.WIND,
        mxinp=10,
        myinp=10,
        excval=-999.0,
        nonstationary=nonstat,
        readinp=readinp,
    )
    logger.info(inpgrid.render())


def test_inpgrid_curvilinear_render(nonstat, readinp):
    inpgrid = UNSTRUCTURED(
        grid_type=GridOptions.WIND,
        excval=-999.0,
        nonstationary=nonstat,
        readinp=readinp,
    )
    logger.info(inpgrid.render())


def test_inpgrids(nonstat, readinp):
    bottom = REGULAR(
        grid_type=GridOptions.BOTTOM,
        xpinp=0.0,
        ypinp=0.0,
        alpinp=0.0,
        mxinp=10,
        myinp=10,
        dxinp=0.1,
        dyinp=0.1,
        excval=-999.0,
        readinp=readinp,
    )
    wind = REGULAR(
        grid_type=GridOptions.WIND,
        xpinp=0.0,
        ypinp=0.0,
        alpinp=0.0,
        mxinp=10,
        myinp=10,
        dxinp=0.1,
        dyinp=0.1,
        excval=-999.0,
        nonstationary=nonstat,
        readinp=readinp,
    )

    inpgrids = INPGRIDS(inpgrids=[bottom, wind])
    logger.info(inpgrids.render())


def test_inpgrids_unique_var(nonstat, readinp):
    bottom = REGULAR(
        grid_type=GridOptions.BOTTOM,
        xpinp=0.0,
        ypinp=0.0,
        alpinp=0.0,
        mxinp=10,
        myinp=10,
        dxinp=0.1,
        dyinp=0.1,
        excval=-999.0,
        readinp=readinp,
    )
    wind = REGULAR(
        grid_type=GridOptions.BOTTOM,
        xpinp=0.0,
        ypinp=0.0,
        alpinp=0.0,
        mxinp=10,
        myinp=10,
        dxinp=0.1,
        dyinp=0.1,
        excval=-999.0,
        nonstationary=nonstat,
        readinp=readinp,
    )

    with pytest.raises(ValidationError):
        INPGRIDS(inpgrids=[bottom, wind])


def test_wind_render():
    wind = WIND(vel=10.0, dir=270.0)
    rendered = wind.render()
    assert "WIND" in rendered
    assert "vel=10.0" in rendered
    assert "dir=270.0" in rendered


def test_ice_render():
    ice = ICE(aice=0.5, hice=1.5)
    rendered = ice.render()
    assert "ICE" in rendered
    assert "aice=0.5" in rendered
    assert "hice=1.5" in rendered


def test_inpgrids_wind_constant_deprecated():
    with pytest.warns(DeprecationWarning, match="WIND.*deprecated"):
        INPGRIDS(inpgrids=[WIND(vel=5.0, dir=180.0)])


def test_inpgrids_ice_constant_deprecated():
    with pytest.warns(DeprecationWarning, match="ICE.*deprecated"):
        INPGRIDS(inpgrids=[ICE(aice=0.8, hice=2.0)])


def test_inpgrid_stationary_scalar_readinp():
    inpgrid = UNSTRUCTURED(grid_type="bottom", readinp=READINP(fname1="bottom.txt"))
    assert inpgrid.cmd() == [
        "INPGRID BOTTOM UNSTRUCTURED",
        "READINP BOTTOM fac=1.0 fname1='bottom.txt' idla=1 nhedf=0 FREE",
    ]


@pytest.mark.parametrize("grid_type", ["bottom", "wind"])
def test_inpgrid_nhedt_needs_nonstationary(nonstat, grid_type):
    kwargs = dict(grid_type=grid_type, readinp=READINP(fname1="test.txt", nhedt=1))
    assert "nhedt=1" in UNSTRUCTURED(nonstationary=nonstat, **kwargs).cmd()[-1]
    with pytest.raises(ValidationError, match="nhedt is only valid for nonstat"):
        UNSTRUCTURED(**kwargs)


@pytest.mark.parametrize("grid_type", [g.value for g in GridOptions])
def test_inpgrid_nhedvec_needs_vector(grid_type):
    kwargs = dict(grid_type=grid_type, readinp=READINP(fname1="test.txt", nhedvec=1))
    if grid_type in ["current", "wind"]:
        assert "nhedvec=1" in UNSTRUCTURED(**kwargs).cmd()[-1]
    else:
        with pytest.raises(ValidationError, match="nhedvec is only valid for"):
            UNSTRUCTURED(**kwargs)


@pytest.mark.parametrize("grid_type", ["vx", "vy", "wx", "wy"])
def test_inpgrid_component_grids_not_supported(grid_type, readinp):
    with pytest.raises(ValidationError):
        UNSTRUCTURED(grid_type=grid_type, readinp=readinp)
