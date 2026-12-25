"""Constants for Deye Clock."""

from datetime import timedelta

DOMAIN = "deye_clock"
SOURCE_DOMAIN = "deye_local"

CONF_SOURCE_ENTRY = "source_entry"
CONF_TIME = "time"
CONF_MAX_DRIFT = "max_drift"

DEFAULT_TIME = "10:10:00"
DEFAULT_MAX_DRIFT = 20  # seconds

# A larger difference is reported, not corrected: Home Assistant may be the one
# that is wrong. Two hours still covers a daylight saving change.
MAX_CORRECTION = 2 * 3600  # seconds
# Moving the clock across midnight could reset the inverter's daily counters twice.
MIDNIGHT_MARGIN = timedelta(minutes=15)
# What the clock may still differ by right after it was set.
ACCEPTED_DRIFT = 10  # seconds

STARTUP_DELAY = 120  # seconds
RETRY_DELAY = 300  # seconds
MAX_ATTEMPTS = 12
