"""Point the exporter at the synthetic test settings (owner, team and org names) before any test imports it."""
import os
from pathlib import Path

os.environ.setdefault("BMX_SETTINGS", str(Path(__file__).resolve().parent / "fixtures" / "export.test.toml"))
