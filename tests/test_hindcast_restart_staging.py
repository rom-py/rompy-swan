"""Offline verification of SWAN HOTSINGLE restart staging."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from rompy.core.data import DataBlob
from rompy.core.time import TimeRange

from rompy_swan.components.boundary import INITIAL
from rompy_swan.config import SwanConfig
from rompy_swan.subcomponents.boundary import HOTSINGLE, RestartEvidence


def fingerprint(value):
    payload = value.model_dump(mode="json") if value is not None else None
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def evidence(config, start, data):
    return RestartEvidence(
        identity="campaign/cycle-001/HOTFILE",
        sha256=hashlib.sha256(data).hexdigest(),
        previous_end=start,
        grid_sha256=fingerprint(config.cgrid.grid),
        spectrum_sha256=fingerprint(config.cgrid.spectrum),
        physics_sha256=fingerprint(config.physics),
    )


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

    config.initial.kind.source = DataBlob(source=source_file)
    config.initial.kind.evidence = evidence(config, runtime.period.start, source_bytes)

    rendered = config(runtime)

    assert (staging / "HOTSINGLE.dat").read_bytes() == source_bytes
    assert (
        rendered["initial"]
        == "INITIAL HOTSTART SINGLE fname='HOTSINGLE.dat' UNFORMATTED"
    )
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
        initial=INITIAL(kind=HOTSINGLE(fname="HOTSINGLE.dat")),
    )
    runtime = SimpleNamespace(
        period=TimeRange(
            start=datetime(2023, 1, 1, tzinfo=timezone.utc),
            end=datetime(2023, 1, 1, 6, tzinfo=timezone.utc),
        ),
        staging_dir=staging,
    )

    config.initial.kind.source = DataBlob(source=missing_source)
    config.initial.kind.evidence = evidence(config, runtime.period.start, b"expected")

    with pytest.raises(FileNotFoundError):
        config(runtime)

    assert not (staging / "HOTSINGLE.dat").exists()


def test_rejects_digest_mismatch_and_filename_escape(tmp_path: Path):
    source_file = tmp_path / "restart.dat"
    source_file.write_bytes(b"unexpected bytes")
    staging = tmp_path / "stage"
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
        initial=INITIAL(kind=HOTSINGLE(fname="restart.dat")),
    )
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    run_period = TimeRange(
        start=start, end=datetime(2023, 1, 1, 6, tzinfo=timezone.utc)
    )
    config.initial.kind.source = DataBlob(source=source_file)
    config.initial.kind.evidence = evidence(config, start, b"trusted bytes")

    with pytest.raises(ValueError, match="SHA-256"):
        config.initial.kind.stage_source(staging, config, run_period)
    assert not (staging / "restart.dat").exists()

    config.initial.kind.evidence = evidence(
        config, start, b"unexpected bytes"
    ).model_copy(update={"grid_sha256": "0" * 64})
    with pytest.raises(ValueError, match="grid_sha256"):
        config.initial.kind.stage_source(staging, config, run_period)
    assert not (staging / "restart.dat").exists()
    good = evidence(config, start, b"unexpected bytes")
    for field in ("spectrum_sha256", "physics_sha256"):
        config.initial.kind.evidence = good.model_copy(update={field: "0" * 64})
        with pytest.raises(ValueError, match=field):
            config.initial.kind.stage_source(staging, config, run_period)
    config.initial.kind.evidence = good.model_copy(
        update={"previous_end": datetime(2022, 12, 31, tzinfo=timezone.utc)}
    )
    with pytest.raises(ValueError, match="previous_end"):
        config.initial.kind.stage_source(staging, config, run_period)

    config.initial.kind.fname = "../escape.dat"
    config.initial.kind.evidence = evidence(config, start, b"unexpected bytes")
    with pytest.raises(ValueError, match="local filename"):
        config.initial.kind.stage_source(staging, config, run_period)
    assert not (tmp_path / "escape.dat").exists()


def test_rejects_existing_staging_destination(tmp_path: Path):
    staging = tmp_path / "stage"
    staging.mkdir()
    existing = staging / "restart.dat"
    existing.write_bytes(b"preserve me")
    source_file = tmp_path / "restart-source.dat"
    source_file.write_bytes(b"restart")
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
        initial=INITIAL(kind=HOTSINGLE(fname="restart.dat")),
    )
    start = datetime(2023, 1, 1, tzinfo=timezone.utc)
    config.initial.kind.source = DataBlob(source=source_file)
    config.initial.kind.evidence = evidence(config, start, b"restart")
    period = TimeRange(start=start, end=datetime(2023, 1, 1, 6, tzinfo=timezone.utc))

    with pytest.raises(FileExistsError):
        config.initial.kind.stage_source(staging, config, period)
    assert existing.read_bytes() == b"preserve me"


def test_local_hotsingle_remains_renderable_without_staging(tmp_path: Path):
    restart = HOTSINGLE(fname="HOTSINGLE.dat")

    restart.stage_source(tmp_path)

    assert restart.cmd() == "HOTSTART SINGLE fname='HOTSINGLE.dat' FREE"
