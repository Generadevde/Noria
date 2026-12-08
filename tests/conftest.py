import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(["noria-tests"])
    from noria.ui import fonts
    fonts.load()
    yield app


@pytest.fixture
def tmp_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    # nada de testes escrevendo na pasta Documentos de verdade (caixa de entrada, projetos novos…)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture
def project(tmp_path, qapp):
    from noria.core.project import Project
    p = Project.create(tmp_path / "projetos", "A Roda", genre="Fantasia", description="Teste")
    yield p
    if not p.closed:
        p.close()


@pytest.fixture
def sample_image(tmp_path, qapp):
    from PySide6.QtGui import QColor, QImage
    img = QImage(640, 400, QImage.Format.Format_RGB32)
    img.fill(QColor("#5fb3a6"))
    path = tmp_path / "mapa.png"
    img.save(str(path))
    return path
