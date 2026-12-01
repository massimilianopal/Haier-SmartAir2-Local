"""Reference profile and pre-validation safeguards."""

DOMAIN = "haier_smartair2_local"
VERSION = "0.1.0"
CONF_PROFILE = "profile"
REFERENCE_PROFILE = "nebula_kzw_w001_word"
REFERENCE_MODEL = "AS15NS1HRA-WF (KZW-W001)"
DEFAULT_NAME = "Haier SmartAir2"
PORT = 56800
PROBE_TIMEOUT = 10.0

# Physical device testing requires a separate approved build and procedure.
# This is deliberately not a user-facing configuration option.
SIMULATOR_ONLY = True
