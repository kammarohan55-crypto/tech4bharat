"""Maaru-Mitra backend."""

# LightGBM must load before pyarrow/pandas: with pyarrow 18.1 loaded first, LightGBM 4.7 crashes with an
# access violation on Windows (native-library clash, found 26 Nov 2026, D73). Importing it here makes every
# process that imports `maaru` safe, whatever the caller imported first.
import lightgbm as _lightgbm  # noqa: F401

__version__ = "0.1.0"
