import json
from pathlib import Path


def test_se8_openapi_unchanged():
    from sahay.main import app

    snapshot = json.loads((Path(__file__).parent / "snapshots/openapi.json").read_text())
    app.openapi_schema = None
    current = json.loads(json.dumps(app.openapi()))
    assert current == snapshot


def test_se8_main_is_small():
    from pathlib import Path

    main_path = Path(__file__).parents[1] / "sahay" / "main.py"
    assert len(main_path.read_text().splitlines()) <= 150
