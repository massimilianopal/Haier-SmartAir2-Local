"""Reference profile and pre-validation safeguards."""

DOMAIN = "haier_smartair2_local"
VERSION = "0.1.0"
CONF_PROFILE = "profile"
REFERENCE_PROFILE = "nebula_kzw_w001_word"
REFERENCE_MODEL = "AS15NS1HRA-WF (KZW-W001)"
DEFAULT_NAME = "Haier SmartAir2"
PORT = 56800
PROBE_TIMEOUT = 10.0

# Recognized reference profile; retain the earlier permission keys for compatibility.
SIMULATOR_ONLY = False
CONF_LAN_CONFIRMED = "confirm_read_only_lan"
CONF_POWER_TRIAL = "confirm_power_trial"
# New consent key: dev.5 authorized only 23–24 °C; never inherit it.
CONF_TEMPERATURE_TRIAL = "confirm_extended_temperature_trial"
CONF_FAN_TRIAL = "confirm_fan_trial"
CONF_COMBINED_TRIAL = "confirm_combined_controls_trial"
CONF_SWING_TRIAL = "confirm_swing_trial"
CONF_MODE_TRIAL = "confirm_mode_trial"
CONF_NON_HEAT_TEMPERATURE_TRIAL = "confirm_non_heat_temperature_trial"
CONF_EXPANDED_MODE_TRIAL = "confirm_expanded_mode_trial"
LEGACY_DOMAIN = "haier_kzw_w002"

# One public setting, translated to the existing validated protocol gates.
CONF_ENABLE_CONTROLS = "enable_controls"
CONTROL_TRIAL_KEYS = (
    CONF_POWER_TRIAL,
    CONF_TEMPERATURE_TRIAL,
    CONF_FAN_TRIAL,
    CONF_COMBINED_TRIAL,
    CONF_SWING_TRIAL,
    CONF_MODE_TRIAL,
    CONF_NON_HEAT_TEMPERATURE_TRIAL,
    CONF_EXPANDED_MODE_TRIAL,
)
