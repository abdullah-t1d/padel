"""Measurement scope, paths and small helpers shared by all scripts."""

import json
import platform
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "analysis"
FLOWGRAPHS = RESULTS / "flowgraphs"

# Measurement scope -------------------------------------------------------
# Application code = what is delivered to run the system. Tests and the
# measurement toolkit are measured separately and are NOT application code.
APPLICATION_PYTHON = ["app.py", "padel_desk/**/*.py"]
APPLICATION_FRONTEND = ["static/*.css", "static/*.js"]
TEST_CODE = ["tests/*.py"]
MEASUREMENT_CODE = ["quality/*.py", "scripts/*.py"]

EXCLUDED = (".venv", "__pycache__", ".git", "docs")

# Functions examined in detail (Halstead tables, flowgraphs, paths).
KEY_FUNCTIONS = [
    ("padel_desk/validation.py", "validate_booking", "Booking validation"),
    ("padel_desk/bookings.py", "find_conflicts", "Booking conflict detection"),
    ("padel_desk/bookings.py", "create_booking", "Booking creation"),
    ("padel_desk/payments.py", "process_payment", "Payment processing"),
    ("padel_desk/bookings.py", "cancel_booking", "Cancellation and refund"),
    ("padel_desk/payments.py", "refund_captured_payment", "Refund processing"),
]


def files(patterns):
    found = []
    for pattern in patterns:
        for path in sorted(ROOT.glob(pattern)):
            rel = path.relative_to(ROOT)
            if path.is_file() and not any(part in EXCLUDED for part in rel.parts):
                found.append(path)
    return found


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def write_json(name, data):
    RESULTS.mkdir(parents=True, exist_ok=True)
    target = RESULTS / name
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def read_json(name, default=None):
    target = RESULTS / name
    if not target.exists():
        return default
    return json.loads(target.read_text(encoding="utf-8"))


def _relative(arg):
    try:
        return Path(arg).resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return arg


def environment():
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        # Paths are made relative so no local directory names are published.
        "argv": " ".join(_relative(arg) for arg in sys.argv),
    }
