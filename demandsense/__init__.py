"""DemandSense AI — core analytics package.

This package holds all data, forecasting and business logic. It must never
import Streamlit, so every function can be unit-tested and reused outside
the dashboard (for example from a notebook, a script or a future API).
"""

__version__ = "1.0.0"
