"""Physical calibration parameter names shared by controller helpers.

This tuple originally sat in controller.py; execution helpers, supplemental
acceptance and the model context all need the same fallback list when an
adapter does not expose validation_parameter_keys().
"""
CALIBRATION_KEYS = ('readout_hz', 'readout_amp', 'drive_hz', 'drive_amp', 'drive_length_s', 'half_pi_amp', 'xy_delay_s')

PARAMETER_ALIASES = {'readout_frequency_hz': 'readout_hz', 'drive_frequency_hz': 'drive_hz',
                     'drive_amplitude': 'drive_amp', 'pi_duration_s': 'drive_length_s',
                     'readout_amplitude': 'readout_amp'}
