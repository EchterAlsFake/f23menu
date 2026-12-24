"""f23menu — GPL-3.0-only."""

import os

# Local inference should never need to contact a model hub or send telemetry.
os.environ["OPENVINO_TELEMETRY_DISABLED"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
