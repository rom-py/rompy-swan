"""
SWAN Configuration Module

This module provides configuration classes for the SWAN model within the ROMPY framework.
"""

import logging
import warnings
from pathlib import Path
from typing import Annotated, Literal, Optional, Union

from pydantic import Field, SerializeAsAny, model_validator
from rompy.core.config import BaseConfig
from rompy.core.responses import Artifact, ArtifactType
from rompy.formatting import get_formatted_header_footer
from rompy.logging import get_logger

from rompy_swan.components import boundary, cgrid, numerics
from rompy_swan.components.group import (
    FORCING,
    INPGRIDS,
    LOCKUP,
    OUTPUT,
    PHYSICS,
    STARTUP,
)
from rompy_swan.components.lockup import COMPUTE
from rompy_swan.grid import SwanGrid
from rompy_swan.interface import (
    BoundaryInterface,
    DataInterface,
    LockupInterface,
    OutputInterface,
)
from rompy_swan.legacy import ForcingData, Outputs, SwanPhysics, SwanSpectrum
from rompy_swan.subcomponents.boundary import HOTSINGLE

logger = get_logger(__name__)

HERE = Path(__file__).parent

DEFAULT_TEMPLATE = str(Path(__file__).parent / "templates" / "swan")


STARTUP_TYPE = Annotated[STARTUP, Field(description="Startup components")]
INITIAL_TYPE = Annotated[boundary.INITIAL, Field(description="Initial component")]
PHYSICS_TYPE = Annotated[PHYSICS, Field(description="Physics components")]
PROP_TYPE = Annotated[numerics.PROP, Field(description="Propagation components")]
NUMERIC_TYPE = Annotated[numerics.NUMERIC, Field(description="Numerics components")]
OUTPUT_TYPE = Annotated[OUTPUT, Field(description="Output components")]
LOCKUP_TYPE = Annotated[LOCKUP, Field(description="Output components")]
CGRID_TYPES = Annotated[
    Union[cgrid.REGULAR, cgrid.CURVILINEAR, cgrid.UNSTRUCTURED],
    Field(description="Cgrid component", discriminator="model_type"),
]
INPGRID_TYPES = Annotated[
    SerializeAsAny[Union[INPGRIDS, DataInterface]],
    Field(description="Input grid components", discriminator="model_type"),
]
BOUNDARY_TYPES = Annotated[
    Union[
        boundary.BOUNDSPEC,
        boundary.BOUNDNEST1,
        boundary.BOUNDNEST2,
        boundary.BOUNDNEST3,
        BoundaryInterface,
    ],
    Field(description="Boundary component", discriminator="model_type"),
]


logger = logging.getLogger(__name__)


class SwanConfig(BaseConfig):
    """SWAN config class.

    TODO: Combine boundary and inpgrid into a single input type.

    Note
    ----
    The `cgrid` is the only required field since it is used to define the swan grid
    object which is passed to other components.

    Time Control
    ------------
    When calling the config with a runtime `TimeRange` object (e.g., from `ModelRun.period`),
    the temporal parameters are set as follows:

    **COMPUTE Components (LOCKUP):**
        - Time values (`tbeg`, `tend`, `delt`) are always from the runtime `TimeRange`
        - Time and interval formatting (`tfmt`, `dfmt`) can be specified in the component's 
          `times` field
        - The runtime `interval` defines the computational timestep (`deltc`)
        - `COMPUTE`, the single computation of stationary mode, has no times; output
          components are then also written without times

    **OUTPUT Components (BLOCK, TABLE, SPECOUT, NESTOUT):**
        - Start time (`tbeg`) is the runtime `start` unless the component's `times`
          field sets it, e.g. to leave out a spin-up period
        - Time interval (`delt`) can be specified in the component's `times` field to 
          override runtime `interval`
        - Time and interval formatting (`tfmt`, `dfmt`) can be specified in the component's 
          `times` field
        - If no `times` field is specified, the component uses runtime `interval` for `delt`

    This allows fine-grained control over:
    - **COMPUTE**: Time and interval formatting
    - **OUTPUT**: Time interval and formatting
    
    All components start at the same time from `ModelRun.period.start`.

    Examples
    --------
    In nonstationary mode, the BLOCK output sets its own interval while the TABLE
    output and the computation use the run interval:

    ```python exec="on" source="above" result="text" session="config-swanconfig"
    import tempfile
    from datetime import timedelta
    from pathlib import Path

    from rompy.core.time import TimeRange
    from rompy.logging import config as logging_config
    from rompy.model import ModelRun
    from rompy_swan.config import SwanConfig
    from rompy_swan.grid import SwanGrid

    logging_config.update(level="WARNING")

    grid = SwanGrid(x0=110.0, y0=-36.0, dx=0.5, dy=0.5, nx=13, ny=15)
    config = SwanConfig(
        startup=dict(mode=dict(kind="nonstationary")),
        cgrid=dict(
            model_type="regular",
            grid=grid.component,
            spectrum=dict(mdc=36, flow=0.04, fhigh=1.0),
        ),
        output=dict(
            # Custom 30-minute output interval
            block=dict(
                model_type="block",
                sname="COMPGRID",
                fname="output.nc",
                output=["hsign"],
                times=dict(delt=timedelta(minutes=30), dfmt="min"),
            ),
            # Uses the run interval (1 hour)
            points=dict(model_type="points", sname="sites", xp=[115.5], yp=[-32.0]),
            table=dict(sname="sites", fname="table.txt", output=["hsign", "dir"]),
        ),
        lockup=dict(compute=dict(model_type="nonstat")),
    )
    period = TimeRange(start="2024-01-01T00", end="2024-01-02T00", interval="1h")
    run = ModelRun(run_id="times", period=period, output_dir=tempfile.mkdtemp(), config=config)
    input_file = (Path(run()) / "INPUT").read_text()
    lines = input_file.splitlines()
    print("\\n".join(line for line in lines if line.startswith(("BLOCK", "TABLE", "COMPUTE", " "))))
    ```

    """

    model_type: Literal["swan", "SWAN"] = Field(
        default="swan",
        description="Model type discriminator",
    )
    template: str = Field(
        default=DEFAULT_TEMPLATE,
        description="The template for SWAN.",
    )
    cgrid: CGRID_TYPES
    startup: Optional[STARTUP_TYPE] = Field(default=None)
    inpgrid: Optional[INPGRID_TYPES] = Field(default=None)
    forcing: Optional[FORCING] = Field(default=None)
    boundary: Optional[BOUNDARY_TYPES] = Field(default=None)
    initial: Optional[INITIAL_TYPE] = Field(default=None)
    physics: Optional[PHYSICS_TYPE] = Field(default=None)
    prop: Optional[PROP_TYPE] = Field(default=None)
    numeric: Optional[NUMERIC_TYPE] = Field(default=None)
    output: Optional[OUTPUT_TYPE] = Field(default=None)
    lockup: Optional[LOCKUP_TYPE] = Field(default=None)

    @property
    def stationary_mode(self) -> bool:
        """True if SWAN runs in stationary mode (MODE STATIONARY, the default)."""
        mode = self.startup.mode if self.startup is not None else None
        return mode is None or mode.kind == "stationary"

    @model_validator(mode="after")
    def compute_consistent_with_mode(self) -> "SwanConfig":
        """Ensure the computation and inputs are possible in the SWAN mode.

        In stationary mode (SWAN's default) SWAN makes a single computation without
        times, `COMPUTE`, and accepts no time information in the inputs and output.
        Computations at given times, `COMPUTE_STAT` and `COMPUTE_NONSTAT`, and the
        time-stamped files written by the data and boundary interfaces need
        MODE NONSTATIONARY.

        """
        compute = self.lockup.compute if self.lockup is not None else None
        if not self.stationary_mode:
            if isinstance(compute, COMPUTE):
                raise ValueError(
                    "COMPUTE is the single computation of stationary mode. In "
                    "nonstationary mode use COMPUTE_STAT or COMPUTE_NONSTAT."
                )
            return self
        advice = (
            "Set startup.mode=MODE(kind='nonstationary') for computations at given "
            "times (COMPUTE_STAT or COMPUTE_NONSTAT) and time-varying inputs."
        )
        if compute is not None and not isinstance(compute, COMPUTE):
            raise ValueError(
                "In stationary mode (MODE STATIONARY, SWAN's default) SWAN makes a "
                "single computation without times, lockup.compute=COMPUTE(). " + advice
            )
        timed_inputs = []
        if self.output is not None:
            writes = []
            for name in self.output._write_fields:
                write = getattr(self.output, name)
                writes += getattr(write, "components", [write])
            writes += [nest.nestout for nest in self.output.nests or []]
            if any(getattr(write, "times", None) is not None for write in writes):
                timed_inputs.append("output components with times")
        if isinstance(self.boundary, BoundaryInterface):
            timed_inputs.append("the boundary interface")
        if isinstance(self.inpgrid, DataInterface) and self.inpgrid.input:
            timed_inputs.append(
                ", ".join(f"the {data.var.value} input" for data in self.inpgrid.input)
            )
        if timed_inputs:
            raise ValueError(
                f"SWAN does not accept time information, used by "
                f"{' and '.join(timed_inputs)}, in stationary mode (MODE STATIONARY is "
                "the default). " + advice
            )
        return self

    def expected_artifacts(self) -> list[Artifact]:
        """Declare configured writes, excluding location/input filenames.

        Hotfile timestamps use the same expansion as the rendered COMPUTE
        commands. Paths describe serial SWAN outputs; MPI hotfile partitions
        are additionally discovered by :meth:`validate_outputs`.
        """
        from rompy_swan.components.output import TEST, BaseWrite

        artifacts = {}

        def add(fname, artifact_type=None):
            path = Path(fname).as_posix()
            if artifact_type is None:
                artifact_type = {
                    ".nc": ArtifactType.NETCDF,
                    ".mat": ArtifactType.OTHER,
                }.get(Path(path).suffix.lower(), ArtifactType.TEXT)
            artifacts[path] = Artifact(path=path, artifact_type=artifact_type)

        def writes(component):
            if isinstance(component, BaseWrite):
                add(component.fname)
            elif isinstance(component, TEST):
                for name in ("fname_par", "fname_s1d", "fname_s2d"):
                    if getattr(component, name) is not None:
                        add(getattr(component, name), ArtifactType.TEXT)
            elif isinstance(component, (list, tuple)):
                for child in component:
                    writes(child)
            elif hasattr(type(component), "model_fields"):
                for name in type(component).model_fields:
                    writes(getattr(component, name))

        if self.output is not None:
            for name in ("block", "table", "specout", "nests", "test"):
                writes(getattr(self.output, name))
        if self.lockup is not None:
            compute = self.lockup.compute
            if compute.hotfile is not None:
                if isinstance(compute, COMPUTE):
                    add(compute.hotfile.fname, ArtifactType.RESTART)
                else:
                    times = compute.times()
                    for index in compute.hotids:
                        add(compute._hotfile(times[index]).fname, ArtifactType.RESTART)
        return list(artifacts.values())

    def validate_outputs(self, output_dir: Path | str) -> list[Artifact]:
        """Discover real files and warn for absent configured outputs."""
        from rompy_swan.artifacts import discover_artifacts

        return discover_artifacts(output_dir, self.expected_artifacts())

    @model_validator(mode="after")
    def no_nor_if_spherical(self) -> "SwanConfig":
        """Ensure SET nor is not prescribed when using spherical coordinates."""
        return self

    @model_validator(mode="after")
    def no_repeating_if_setup(self) -> "SwanConfig":
        """Ensure COORD repeating not set when using set-up."""
        return self

    @model_validator(mode="after")
    def alp_is_zero_if_spherical(self) -> "SwanConfig":
        """Ensure alp is zero when using spherical coordinates."""
        return self

    @model_validator(mode="after")
    def cgrid_contain_inpgrids(self) -> "SwanConfig":
        """Ensure all inpgrids are inside the cgrid area."""
        return self

    @model_validator(mode="after")
    def layer_defined_if_no_mud_inpgrid(self) -> "SwanConfig":
        """Ensure layer is set in MUD command if not defined with INPGRID MUD."""
        return self

    model_validator(mode="after")

    def transm_msc_mdc(self) -> "SwanConfig":
        """Ensure the number of transmission coefficients match msc and mdc."""
        return self

    @model_validator(mode="after")
    def locations_2d(self) -> "SwanConfig":
        """Ensure Location components not used in 1D mode."""
        # FRAME, GROUP, RAY, ISOLINE and NGRID not in 1D
        # BLOCK and NESTOUT not in 1D
        # GROUP not in unstructured
        return self

    @model_validator(mode="after")
    def group_within_cgrid(self) -> "SwanConfig":
        """Ensure group indices are contained in computational grid."""
        return self

    @model_validator(mode="after")
    def not_curvilinear_if_ray(self) -> "SwanConfig":
        """Ensure bottom and water level grids are not curvilinear for RAY."""
        return self

    @model_validator(mode="after")
    def resolve_segment_ij_sentinels(self) -> "SwanConfig":
        """Replace -1 sentinel values in BOUNDSPEC SEGMENT IJ with grid max indices.

        SWAN terminates the SEGMENT IJ reading loop when it encounters a negative i
        value, so -1 cannot be used literally. This validator allows users to specify
        -1 as a shorthand for the last grid index (mx for i, my for j) and replaces
        it with the actual value derived from the cgrid definition.
        """
        from rompy_swan.subcomponents.base import IJ
        from rompy_swan.subcomponents.boundary import SEGMENT

        if not isinstance(self.boundary, boundary.BOUNDSPEC):
            return self
        if not isinstance(self.boundary.location, SEGMENT):
            return self
        if not isinstance(self.boundary.location.points, IJ):
            return self

        points = self.boundary.location.points
        if -1 not in points.i and -1 not in points.j:
            return self

        grid = self.cgrid.grid
        if not hasattr(grid, "mx") or not hasattr(grid, "my"):
            return self

        new_i = [grid.mx if v == -1 else v for v in points.i]
        new_j = [grid.my if v == -1 else v for v in points.j]

        logger.info(
            f"Resolved SEGMENT IJ sentinel -1 values to grid max indices "
            f"(mx={grid.mx}, my={grid.my}): i={new_i}, j={new_j}"
        )

        new_points = points.model_copy(update={"i": new_i, "j": new_j})
        new_location = self.boundary.location.model_copy(update={"points": new_points})
        self.boundary = self.boundary.model_copy(update={"location": new_location})

        return self

    @property
    def grid(self):
        """Define a SwanGrid from the cgrid field."""
        return SwanGrid.from_component(self.cgrid.grid)

    def _format_value(self, obj):
        """Custom formatter for SwanConfig values.

        This method provides special formatting for specific types used in
        SwanConfig such as grid, boundary, and output components.

        Args:
            obj: The object to format

        Returns:
            A formatted string or None to use default formatting
        """
        # Import specific types if needed
        from rompy.logging import LoggingConfig

        from rompy_swan.grid import SwanGrid

        # Get ASCII mode setting from LoggingConfig
        logging_config = LoggingConfig()
        USE_ASCII_ONLY = logging_config.use_ascii

        # Format SwanConfig (self-formatting)
        if isinstance(obj, SwanConfig):
            header, footer, bullet = get_formatted_header_footer(
                title="SWAN COMPONENTS CONFIGURATION", use_ascii=USE_ASCII_ONLY
            )

            lines = [header]

            # Add computational grid info if available
            if hasattr(obj, "cgrid") and obj.cgrid:
                grid_name = type(obj.cgrid).__name__
                lines.append(f"  {bullet} Computational Grid: {grid_name}")
                # Try to add grid details
                if hasattr(obj.cgrid, "grid"):
                    grid = obj.cgrid.grid
                    if hasattr(grid, "mx") and hasattr(grid, "my"):
                        lines.append(f"      Resolution: {grid.mx}x{grid.my} cells")
                    if hasattr(grid, "xp") and hasattr(grid, "yp"):
                        lines.append(f"      Origin: ({grid.xp}, {grid.yp})")
                    if hasattr(grid, "alp"):
                        lines.append(f"      Rotation: {grid.alp}°")
                    if hasattr(grid, "xlen") and hasattr(grid, "ylen"):
                        lines.append(f"      Size: {grid.xlen}x{grid.ylen}")

            # List all non-None components
            components = {
                "Startup": obj.startup,
                "Input Grid": obj.inpgrid,
                "Boundary": obj.boundary,
                "Initial": obj.initial,
                "Physics": obj.physics,
                "Propagation": obj.prop,
                "Numerics": obj.numeric,
                "Output": obj.output,
                "Lock-up": obj.lockup,
            }

            for name, component in components.items():
                if component is not None:
                    if name == "Input Grid" and isinstance(component, list):
                        lines.append(f"  {bullet} {name}: {len(component)} grid(s)")
                        for i, ingrid in enumerate(component):
                            lines.append(f"      Grid {i+1}: {type(ingrid).__name__}")
                            # Try to add more details for each input grid
                            var_name = getattr(ingrid, "var", "unknown")
                            lines.append(f"          Variable: {var_name}")
                    else:
                        lines.append(f"  {bullet} {name}: {type(component).__name__}")
                        # Add details for physics if available
                        if name == "Physics" and hasattr(component, "gen"):
                            gen_type = type(component.gen).__name__
                            lines.append(f"      Generation: {gen_type}")
                            if hasattr(component, "breaking"):
                                break_type = type(component.breaking).__name__
                                lines.append(f"      Breaking: {break_type}")
                            if hasattr(component, "friction"):
                                fric_type = type(component.friction).__name__
                                lines.append(f"      Friction: {fric_type}")
                        # Add details for output if available
                        if name == "Output" and hasattr(component, "quantity"):
                            if hasattr(component.quantity, "quantities"):
                                qtys = component.quantity.quantities
                                qty_count = len(qtys) if isinstance(qtys, list) else 1
                                lines.append(
                                    f"      Quantities: {qty_count} output group(s)"
                                )
                            if hasattr(component, "block"):
                                lines.append("      Block output: Yes")
                            if hasattr(component, "specout"):
                                lines.append("      Spectral output: Yes")

            # Add template info if available
            if hasattr(obj, "template"):
                template_path = obj.template
                if len(template_path) > 50:  # Truncate long paths
                    template_path = "..." + template_path[-47:]
                lines.append(f"\n  {bullet} Template: {template_path}")

            lines.append(footer)
            return "\n".join(lines)

        # Format SwanGrid with relevant grid details
        if (
            hasattr(obj, "grid")
            and hasattr(obj, "cgrid")
            and hasattr(obj.cgrid, "grid")
        ):
            grid = obj.cgrid.grid

            header, footer, _ = get_formatted_header_footer(
                title="COMPUTATIONAL GRID", use_ascii=USE_ASCII_ONLY
            )

            return (
                f"{header}\n"
                f"  Type:       {getattr(grid, 'grid_type', 'REG')}\n"
                f"  Resolution: {getattr(grid, 'mx', 0)}x{getattr(grid, 'my', 0)} cells\n"
                f"  Origin:     ({getattr(grid, 'xp', 0.0)}, {getattr(grid, 'yp', 0.0)})\n"
                f"  Rotation:   {getattr(grid, 'alp', 0.0)}°\n"
                f"  Size:       {getattr(grid, 'xlen', 0.0)}x{getattr(grid, 'ylen', 0.0)}\n"
                f"{footer}"
            )

        # Format CGRID component directly
        from rompy_swan.components.cgrid import REGULAR

        if isinstance(obj, REGULAR):
            grid = obj.grid

            header, footer, bullet = get_formatted_header_footer(
                title="GRID CONFIGURATION", use_ascii=USE_ASCII_ONLY
            )

            lines = [header]
            lines.append(f"  {bullet} Type:       {getattr(grid, 'grid_type', 'REG')}")
            lines.append(
                f"  {bullet} Resolution: {getattr(grid, 'mx', 0)}x{getattr(grid, 'my', 0)} cells"
            )
            lines.append(
                f"  {bullet} Origin:     ({getattr(grid, 'xp', 0.0)}, {getattr(grid, 'yp', 0.0)})"
            )
            lines.append(f"  {bullet} Rotation:   {getattr(grid, 'alp', 0.0)}°")
            lines.append(
                f"  {bullet} Size:       {getattr(grid, 'xlen', 0.0)}x{getattr(grid, 'ylen', 0.0)}"
            )

            # Add spectrum details if available
            if hasattr(obj, "spectrum"):
                spectrum = obj.spectrum
                lines.append("")
                lines.append(f"  {bullet} Spectrum:")
                if hasattr(spectrum, "mdc"):
                    lines.append(f"      Direction bins: {spectrum.mdc}")
                if hasattr(spectrum, "flow") and hasattr(spectrum, "fhigh"):
                    lines.append(
                        f"      Frequency range: {spectrum.flow} - {spectrum.fhigh} Hz"
                    )

            lines.append(footer)
            return "\n".join(lines)

        # Format grid directly

        if isinstance(obj, SwanGrid):
            header, footer, _ = get_formatted_header_footer(
                title="SWAN GRID", use_ascii=USE_ASCII_ONLY
            )

            # Try to get values with fallback to None
            mx = getattr(obj, "mx", None)
            my = getattr(obj, "my", None)
            xp = getattr(obj, "xp", None)
            yp = getattr(obj, "yp", None)
            alp = getattr(obj, "alp", None)

            lines = [header]
            if mx and my:
                lines.append(f"  Resolution: {mx}x{my} cells")
            if xp and yp:
                lines.append(f"  Origin:     ({xp}, {yp})")
            if alp is not None:
                lines.append(f"  Rotation:   {alp}°")
            lines.append(footer)
            return "\n".join(lines)

        # Format boundary components
        if hasattr(obj, "boundary") and obj.boundary is not None:
            count = 1
            if hasattr(obj.boundary, "boundaries"):
                count = len(obj.boundary.boundaries)

            header, footer, _ = get_formatted_header_footer(
                title="BOUNDARY CONDITIONS", use_ascii=USE_ASCII_ONLY
            )

            boundary_type = getattr(obj.boundary, "type", "spectral")
            return (
                f"{header}\n"
                f"  Type:     {boundary_type}\n"
                f"  Segments: {count}\n"
                f"{footer}"
            )

        # Format output components
        if hasattr(obj, "output") and obj.output is not None:
            locations = []
            if hasattr(obj.output, "locations"):
                locations = obj.output.locations

            header, footer, bullet = get_formatted_header_footer(
                title="OUTPUT CONFIGURATION", use_ascii=USE_ASCII_ONLY
            )

            lines = [header]
            lines.append(f"  {bullet} Locations: {len(locations)}")

            if hasattr(obj.output, "format"):
                output_format = getattr(obj.output, "format", "default")
                lines.append(f"  {bullet} Format:    {output_format}")

            if hasattr(obj.output, "variables"):
                variables = getattr(obj.output, "variables", [])
                if variables:
                    lines.append(
                        f"  {bullet} Variables: {', '.join(variables) if len(variables) < 5 else f'{len(variables)} variables'}"
                    )

            # Add detailed output info if available
            if hasattr(obj.output, "quantity"):
                lines.append(f"  {bullet} Output quantities configuration available")

            if hasattr(obj.output, "block"):
                lines.append(f"  {bullet} Block output configuration available")

            if hasattr(obj.output, "specout"):
                lines.append(f"  {bullet} Spectral output configuration available")

            lines.append(footer)
            return "\n".join(lines)

        # Format output component directly
        if hasattr(obj, "model_type") and getattr(obj, "model_type") == "output":
            header, footer, bullet = get_formatted_header_footer(
                title="OUTPUT CONFIGURATION", use_ascii=USE_ASCII_ONLY
            )

            lines = [header]

            # Points output
            if hasattr(obj, "points"):
                points = obj.points
                sname = getattr(points, "sname", "unknown")
                xp = getattr(points, "xp", [])
                yp = getattr(points, "yp", [])
                if isinstance(xp, list) and isinstance(yp, list):
                    num_points = min(len(xp), len(yp))
                else:
                    num_points = 1

                lines.append(f"  {bullet} Output Points: {num_points}")
                lines.append(f"      Name: {sname}")

            # Output quantities
            if hasattr(obj, "quantity"):
                qty = obj.quantity
                if hasattr(qty, "quantities") and isinstance(qty.quantities, list):
                    lines.append(
                        f"  {bullet} Output Quantities: {len(qty.quantities)} groups"
                    )
                    for i, group in enumerate(qty.quantities):
                        if hasattr(group, "output") and len(group.output) > 0:
                            outputs = group.output
                            if len(outputs) < 5:
                                lines.append(f"      Group {i+1}: {', '.join(outputs)}")
                            else:
                                lines.append(
                                    f"      Group {i+1}: {len(outputs)} variables"
                                )

            # Table output
            if hasattr(obj, "table"):
                table = obj.table
                sname = getattr(table, "sname", "unknown")
                fname = getattr(table, "fname", "unknown")
                lines.append(f"  {bullet} Table Output:")
                lines.append(f"      Name: {sname}")
                lines.append(f"      File: {fname}")
                if hasattr(table, "output"):
                    outputs = table.output
                    if len(outputs) < 5:
                        lines.append(f"      Variables: {', '.join(outputs)}")
                    else:
                        lines.append(f"      Variables: {len(outputs)} variables")

            # Block output
            if hasattr(obj, "block"):
                block = obj.block
                sname = getattr(block, "sname", "unknown")
                fname = getattr(block, "fname", "unknown")
                lines.append(f"  {bullet} Block Output:")
                lines.append(f"      Name: {sname}")
                lines.append(f"      File: {fname}")
                if hasattr(block, "output"):
                    outputs = block.output
                    if len(outputs) < 5:
                        lines.append(f"      Variables: {', '.join(outputs)}")
                    else:
                        lines.append(f"      Variables: {len(outputs)} variables")

            # Spectral output
            return None

        # Use the new formatting framework
        from rompy.formatting import format_value

        return format_value(obj)

    def __call__(self, runtime) -> str:
        # Use the new LoggingConfig for logging settings
        from rompy.logging import LoggingConfig

        logging_config = LoggingConfig()
        SIMPLE_LOGS = logging_config.format == "simple"

        # Use the log_box utility function
        from rompy.formatting import log_box

        log_box(title="PROCESSING SWAN CONFIGURATION", logger=logger)

        period = runtime.period
        staging_dir = runtime.staging_dir

        # Log configuration components
        logger.info("Configuration components:")
        if self.cgrid:
            if SIMPLE_LOGS:
                logger.info(f"CGRID: {type(self.cgrid).__name__}")
            else:
                logger.info(f"  - CGRID: {type(self.cgrid).__name__}")
            # Log grid details using _format_value
            grid_str = self._format_value(self.cgrid)
            if grid_str:
                for line in grid_str.split("\n"):
                    if SIMPLE_LOGS:
                        logger.info(f"{line}")
                    else:
                        logger.info(f"    {line}")
        if self.startup:
            if SIMPLE_LOGS:
                logger.info(f"Startup: {type(self.startup).__name__}")
            else:
                logger.info(f"  - Startup: {type(self.startup).__name__}")
            # Log startup details using _format_value
            startup_str = self._format_value(self.startup)
            if startup_str:
                for line in startup_str.split("\n"):
                    if SIMPLE_LOGS:
                        logger.info(f"{line}")
                    else:
                        logger.info(f"    {line}")
        if self.inpgrid:
            if isinstance(self.inpgrid, list):
                if SIMPLE_LOGS:
                    logger.info(f"Input Grids: {len(self.inpgrid)} grid(s)")
                else:
                    logger.info(f"  - Input Grids: {len(self.inpgrid)} grid(s)")
                # Log details for each input grid
                for i, inpgrid in enumerate(self.inpgrid):
                    if SIMPLE_LOGS:
                        logger.info(f"Input Grid {i+1}: {type(inpgrid).__name__}")
                    else:
                        logger.info(f"    Input Grid {i+1}: {type(inpgrid).__name__}")
                    inpgrid_str = self._format_value(inpgrid)
                    if inpgrid_str:
                        for line in inpgrid_str.split("\n"):
                            if SIMPLE_LOGS:
                                logger.info(f"  {line}")
                            else:
                                logger.info(f"      {line}")
            else:
                if SIMPLE_LOGS:
                    logger.info(f"Input Grid: {type(self.inpgrid).__name__}")
                else:
                    logger.info(f"  - Input Grid: {type(self.inpgrid).__name__}")
                # Log input grid details using _format_value
                inpgrid_str = self._format_value(self.inpgrid)
                if inpgrid_str:
                    for line in inpgrid_str.split("\n"):
                        if SIMPLE_LOGS:
                            logger.info(f"  {line}")
                        else:
                            logger.info(f"    {line}")
        if self.boundary:
            if SIMPLE_LOGS:
                logger.info(f"Boundary: {type(self.boundary).__name__}")
            else:
                logger.info(f"  - Boundary: {type(self.boundary).__name__}")
            # Log boundary details using _format_value
            boundary_str = self._format_value(self.boundary)
            if boundary_str:
                for line in boundary_str.split("\n"):
                    if SIMPLE_LOGS:
                        logger.info(f"{line}")
                    else:
                        logger.info(f"    {line}")
        if self.physics:
            if SIMPLE_LOGS:
                logger.info(f"Physics: {type(self.physics).__name__}")
            else:
                logger.info(f"  - Physics: {type(self.physics).__name__}")
            # Log physics details using _format_value
            physics_str = self._format_value(self.physics)
            if physics_str:
                for line in physics_str.split("\n"):
                    if SIMPLE_LOGS:
                        logger.info(f"{line}")
                    else:
                        logger.info(f"    {line}")
        if self.output:
            if SIMPLE_LOGS:
                logger.info(f"Output: {type(self.output).__name__}")
            else:
                logger.info(f"  - Output: {type(self.output).__name__}")
            # Log output details using _format_value
            output_str = self._format_value(self.output)
            if output_str:
                for line in output_str.split("\n"):
                    if SIMPLE_LOGS:
                        logger.info(f"{line}")
                    else:
                        logger.info(f"    {line}")

        # Interface the runtime with components that require times
        # Output times are only allowed in nonstationary mode
        if self.output and not self.stationary_mode:

            logger.debug("Configuring output interface with period")
            self.output = OutputInterface(group=self.output, period=period).group
        if self.lockup:

            logger.debug("Configuring lockup interface with period")
            self.lockup = LockupInterface(group=self.lockup, period=period).group

        # Render each group component before passing to template
        logger.info("Rendering SWAN configuration components")
        logger.debug("Rendering CGRID configuration")
        ret = {"cgrid": self.cgrid.render()}
        if self.startup:
            logger.debug("Rendering startup configuration")
            ret["startup"] = self.startup.render()
        if self.initial:
            logger.debug("Rendering initial configuration")
            if isinstance(self.initial.kind, HOTSINGLE):
                self.initial.kind.stage_source(staging_dir, self, period)
            ret["initial"] = self.initial.render()
        if self.physics:
            logger.debug("Rendering physics configuration")
            ret["physics"] = self.physics.render()
        if self.prop:
            logger.debug("Rendering propagation configuration")
            ret["prop"] = self.prop.render()
        if self.numeric:
            logger.debug("Rendering numeric configuration")
            ret["numeric"] = self.numeric.render()
        if self.output:
            logger.debug("Rendering output configuration")
            ret["output"] = self.output.render()
        if self.lockup:
            logger.debug("Rendering lockup configuration")
            ret["lockup"] = self.lockup.render()

        if self.forcing:
            logger.debug("Rendering constant forcing configuration")
            ret["forcing"] = self.forcing.render()

        # inpgrid / boundary may use the Interface api so we need passing the args
        if self.inpgrid and isinstance(self.inpgrid, DataInterface):
            logger.debug("Rendering inpgrid configuration with data interface")
            ret["inpgrid"] = self.inpgrid.render(staging_dir, self.grid, period)
        elif self.inpgrid:
            logger.debug("Rendering inpgrid configuration")
            ret["inpgrid"] = self.inpgrid.render()
        if self.boundary and isinstance(self.boundary, BoundaryInterface):
            logger.debug("Rendering boundary configuration with boundary interface")
            ret["boundary"] = self.boundary.render(staging_dir, self.grid, period)
        elif self.boundary:
            logger.debug("Rendering boundary configuration")
            ret["boundary"] = self.boundary.render()

        # Use formatting utilities imported at the top of the file

        # Use the log_box utility function
        from rompy.formatting import log_box

        log_box(title="SWAN CONFIGURATION RENDERING COMPLETE", logger=logger)

        return ret


# Deprecated alias for backward compatibility
class SwanConfigComponents(SwanConfig):
    """Deprecated: Use SwanConfig instead.

    This class is deprecated and will be removed in a future version.
    Please use SwanConfig instead of SwanConfigComponents.
    """

    model_type: Literal["swanconfig", "SWANCONFIG"] = Field(
        default="swanconfig",
        description="Model type discriminator",
    )

    def __init__(self, **kwargs):
        warnings.warn(
            "SwanConfigComponents is deprecated and will be removed in a future version. "
            "Please use SwanConfig instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        super().__init__(**kwargs)
