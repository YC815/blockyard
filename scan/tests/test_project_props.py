import json

from scan.game import room as R
from scan.game.props import load_project, project_of


def test_project_props_registered(tmp_path):
    proj = tmp_path / "學校"
    (proj / "家具").mkdir(parents=True)
    (proj / "project.json").write_text("{}")
    (proj / "家具" / "t_box.py").write_text(
        "from dataclasses import dataclass\n"
        "from scan.game.mesh import box\n"
        "@dataclass\nclass TestProjBox:\n"
        "    \"\"\"測試方塊\"\"\"\n"
        "    w: float = 0.5\n"
        "    def parts(self):\n"
        "        return [('t_box', box([0, 0.25, 0], [self.w, 0.5, self.w]))]\n")
    sp = proj / "遊戲版" / "房間"
    sp.mkdir(parents=True)
    (sp / "instances.json").write_text(json.dumps({"types": {"b": {"kind": "TestProjBox"}}, "items": []}))
    assert project_of(sp) == proj.resolve()
    assert "TestProjBox" in load_project(sp)
    R.load_spec(sp / "instances.json")
    assert "TestProjBox" in R.KINDS


def test_no_project(tmp_path):
    assert load_project(tmp_path) == {}
