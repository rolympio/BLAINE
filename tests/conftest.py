import pytest


@pytest.fixture(autouse=True)
def _pasta_ensaios_temporaria(tmp_path, monkeypatch):
    """Os testes nunca gravam ensaios na pasta Documentos de quem roda o build."""
    monkeypatch.setenv("BLAINE_ENSAIOS", str(tmp_path / "ensaios_teste"))
