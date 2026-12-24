import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication(["f23menu-test"])
    app.setQuitOnLastWindowClosed(False)
    return app
