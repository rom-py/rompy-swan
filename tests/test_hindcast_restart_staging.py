"""Offline verification of SWAN HOTSINGLE restart staging."""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from rompy.core.data import DataBlob
from rompy.core.time import TimeRange

from rompy_swan.components.boundary import INITIAL
from rompy_swan.config import SwanConfig
from rompy_swan.subcomponents.boundary import HOTSINGLE


def test_render_stages_hotsingle_source_bytes_to_local_input_name(tmp_path: Path):
    source_file = tmp_path / "terminal-hotfile.dat"
    source_bytes = b"verified terminal restart bytes\x00\x01"
    source_file.write_bytes(source_bytes)
    staging = tmp_path / "next-cycle"
    staging.mkdir()
    config = SwanConfig(
        cgrid={
            "model_type": "regular",
            "spectrum": {"mdc": 36, "flow": 0.04, "fhigh": 0.4},
            "grid": {
                "xp": 0,
                "yp": 0,
                "alp": 0,
                "xlen": 1,
                "ylen": 1,
                "mx": 10,
                "my": 10,
            },
        },
        initial=INITIAL(
            kind=HOTSINGLE(
                fname="HOTSINGLE.dat",
                format="unformatted",
                source=DataBlob(source=source_file),
            )
        ),
    )
    runtime = SimpleNamespace(
        period=TimeRange(
            start=datetime(2023, 1, 1, tzinfo=timezone.utc),
            end=datetime(2023, 1, 1, 6, tzinfo=timezone.utc),
        ),
        staging_dir=staging,
    )

    rendered = config(runtime)

    assert (staging / "HOTSINGLE.dat").read_bytes() == source_bytes
    assert rendered["initial"] == "INITIAL HOTSTART SINGLE fname='HOTSINGLE.dat' UNFORMATTED"
    assert str(source_file) not in rendered["initial"]


def test_render_propagates_hotsingle_staging_failure(tmp_path: Path):
    missing_source = tmp_path / "missing-hotfile.dat"
    staging = tmp_path / "next-cycle"
    staging.mkdir()
    config = SwanConfig(
        cgrid={
            "model_type": "regular",
            "spectrum": {"mdc": 36, "flow": 0.04, "fhigh": 0.4},
            "grid": {
                "xp": 0,
                "yp": 0,
                "alp": 0,
                "xlen": 1,
                "ylen": 1,
                "mx": 10,
                "my": 10,
            },
        },
        initial=INITIAL(
            kind=HOTSINGLE(
                fname="HOTSINGLE.dat", source=DataBlob(source=missing_source)
            )
        ),
    )
    runtime = SimpleNamespace(
        period=TimeRange(
            start=datetime(2023, 1, 1, tzinfo=timezone.utc),
            end=datetime(2023, 1, 1, 6, tzinfo=timezone.utc),
        ),
        staging_dir=staging,
    )

    with pytest.raises(FileNotFoundError):
        config(runtime)

    assert not (staging / "HOTSINGLE.dat").exists()


def test_local_hotsingle_remains_renderable_without_staging(tmp_path: Path):
    restart = HOTSINGLE(fname="HOTSINGLE.dat")

    restart.stage_source(tmp_path)

    assert restart.cmd() == "HOTSTART SINGLE fname='HOTSINGLE.dat' FREE"
