import json

import pytest
from conftest import Gadget

from pyengine.core import (Color, Folder, Game, ProjectError, Script, Vector3,
                           load_project, save_project)


def sample():
    game = Game("Demo")
    a = Gadget("a", parent=game.workspace, position=Vector3(1, -3, 2), color=Color(9, 8, 7))
    Gadget("b", parent=game.workspace, target=a)
    Script("Main: ../x", parent=game.scripts, source='print("hé")\r\n# end')
    Script("native", parent=game.scripts, language="c", source="int x;\n")
    return game


def snapshot(node):
    props = {k: getattr(node, k) for k in node.properties()}
    props = {k: (v.id if hasattr(v, "children") else v) for k, v in props.items()}
    return node.class_name, node.id, props, [snapshot(c) for c in node.children]


def test_round_trip_is_unchanged(tmp_path):
    game = sample()
    save_project(game, tmp_path, "3d")
    loaded, kind = load_project(tmp_path)
    assert kind == "3d" and snapshot(loaded) == snapshot(game)
    with pytest.raises(ValueError):
        loaded.gui.destroy()
    assert sorted(p.suffix for p in (tmp_path / "scripts").iterdir()) == [".c", ".py"]


def test_second_save_keeps_backup_and_sets_aside_removed_scripts(tmp_path):
    game = sample()
    save_project(game, tmp_path)
    first = (tmp_path / "scene.json").read_text()
    game.scripts.find("native").destroy()
    save_project(game, tmp_path)
    assert (tmp_path / "scene.json.bak").read_text() == first
    assert not list((tmp_path / "scripts").glob("*.c"))
    assert list((tmp_path / "scripts").glob("*.c.bak"))


def edit(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


@pytest.mark.parametrize("name, change", [
    ("project.json", lambda d: d.update(format_version=3)),
    ("project.json", lambda d: d.update(format_version="1")),
    ("scene.json", lambda d: d.update({"class": "Nope"})),
    ("scene.json", lambda d: d["children"].pop()),
    ("scene.json", lambda d: d["children"].append(d["children"][0])),
    ("scene.json", lambda d: d["children"][3]["children"][0].update(source_file="../p.py")),
    ("scene.json", lambda d: d["children"][0]["children"][0]["props"].update(evil=1)),
    ("scene.json", lambda d: d["children"][0]["children"][0]["props"].update(size="x")),
])
def test_bad_projects_are_refused(tmp_path, name, change):
    save_project(sample(), tmp_path)
    edit(tmp_path / name, change)
    with pytest.raises(ProjectError):
        load_project(tmp_path)


def test_truncated_file_is_refused(tmp_path):
    save_project(sample(), tmp_path)
    (tmp_path / "scene.json").write_text('{"class": "Ga')
    with pytest.raises(ProjectError):
        load_project(tmp_path)


def test_failed_save_leaves_old_project(tmp_path, monkeypatch):
    game = sample()
    save_project(game, tmp_path)
    before = (tmp_path / "scene.json").read_text()

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", fail)
    Folder(parent=game.workspace)
    with pytest.raises(OSError):
        save_project(game, tmp_path)
    assert (tmp_path / "scene.json").read_text() == before


def test_crafted_id_is_refused(tmp_path):
    save_project(sample(), tmp_path)
    edit(tmp_path / "scene.json",
         lambda d: d["children"][3]["children"][0].update(id="/../../escaped"))
    with pytest.raises(ProjectError):
        load_project(tmp_path)


def test_save_does_not_write_through_links(tmp_path):
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    (project / "project.json.tmp").symlink_to(outside / "keep.txt")
    save_project(sample(), project)
    assert (outside / "keep.txt").read_text() == "keep"
    (project / "project.json.bak").symlink_to(outside / "keep.txt")
    save_project(sample(), project)
    assert (outside / "keep.txt").read_text() == "keep"


def test_save_refuses_linked_scripts_folder(tmp_path):
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "scripts").symlink_to(outside)
    with pytest.raises(ProjectError):
        save_project(sample(), project)
    assert not list(outside.iterdir())


def test_script_name_cannot_leave_scripts_folder(tmp_path):
    save_project(sample(), tmp_path)
    (tmp_path / "real.py").write_text("print('exists')")
    edit(tmp_path / "scene.json",
         lambda d: d["children"][3]["children"][0].update(source_file="../real.py"))
    with pytest.raises(ProjectError, match="unsafe"):
        load_project(tmp_path)


def test_a_y_up_3d_project_is_turned_z_up(tmp_path):
    from pyengine.core import Animation, Part, Terrain, Vector3

    game = Game()
    Part("p", game.workspace, position=Vector3(1, 2, 3), size=Vector3(4, 5, 6),
         rotation=Vector3(10, 20, 30), color=Color(1, 2, 3))
    Terrain("land", game.workspace, cells=1, heights="1 2 3 4")
    Animation("walk", game.workspace,
              keyframes='[{"time":0,"root":[1,2,3,0,90,0],"pose":{"a":[0,1,0,0,0,0]}}]')
    save_project(game, tmp_path, "3d")
    edit(tmp_path / "project.json", lambda d: d.update(format_version=1))  # as an old one
    world = load_project(tmp_path)[0].workspace
    part, land = world.find("p"), world.find("land")
    assert part.position == Vector3(1, -3, 2) and part.size == Vector3(4, 6, 5)
    assert part.rotation == Vector3(10, -30, 20) and part.color == Color(1, 2, 3)
    assert land.heights == "3 4 1 2"
    frame = world.find("walk").frames()[0]
    assert frame["root"] == [1, -3, 2, 0, 0, 90] and frame["pose"]["a"] == [0, 0, 1, 0, 0, 0]
