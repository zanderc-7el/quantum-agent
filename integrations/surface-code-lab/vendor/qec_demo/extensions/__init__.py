"""Opt-in tools for next-generation experiments; old notebooks remain valid."""
from .contracts import capability_table, require_provider
from .device import DeviceSpec, build_schedule, apply_device_timing
from .calibration import read_calibration, apply_calibration
from .plots import plot_schedule
from .coherence import reference_flips, apply_coherence
from .workflow import (prepare_device_experiment, freeze_device_config, run_prepared,
                       export_prepared, budget_table, execute_device_config)

__all__ = ['capability_table','require_provider','DeviceSpec','build_schedule',
           'apply_device_timing','read_calibration','apply_calibration',
           'prepare_device_experiment','freeze_device_config','run_prepared',
           'export_prepared','budget_table','execute_device_config','plot_schedule',
           'reference_flips','apply_coherence']
