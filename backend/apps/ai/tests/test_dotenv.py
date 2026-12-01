import os

from config import settings as cfg


def test_dotenv_loader_reads_without_overriding(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        '# commentaire\nTEACHERS_A=anthropic\nTEACHERS_X="avec guillemets"\nexport TEACHERS_Y=1\nTEACHERS_DEJA=fichier\n')
    monkeypatch.setattr(cfg, "BASE_DIR", tmp_path / "backend")
    monkeypatch.setenv("TEACHERS_DEJA", "serveur")
    for k in ("TEACHERS_A", "TEACHERS_X", "TEACHERS_Y"):
        monkeypatch.delenv(k, raising=False)
    cfg._load_dotenv(force=True)
    assert os.environ["TEACHERS_A"] == "anthropic" and os.environ["TEACHERS_X"] == "avec guillemets"
    assert os.environ["TEACHERS_Y"] == "1" and os.environ["TEACHERS_DEJA"] == "serveur"
    for k in ("TEACHERS_A", "TEACHERS_X", "TEACHERS_Y"):
        os.environ.pop(k, None)
