from pathlib import Path
from unittest.mock import call
from unittest.mock import patch
import warnings

import pytest

from pdoc import pdoc
from pdoc.__main__ import _nicer_showwarning
from pdoc.__main__ import cli

here = Path(__file__).parent


def test_cli(capsys, tmp_path):
    cli([str(here / "testdata" / "demo_long.py"), "-o", str(tmp_path)])
    assert (tmp_path / "demo_long.html").read_text().startswith("<!doctype html>")
    assert (tmp_path / "index.html").read_text().startswith("<!doctype html>")

    with pytest.raises(SystemExit, match="1"):
        cli([])
    assert capsys.readouterr().out.startswith("usage:")


def test_cli_version(capsys):
    cli(["--version"])
    assert "pdoc:" in capsys.readouterr().out


def test_cli_web(capsys):
    with patch("pdoc.web.open_browser") as open_browser:
        with patch(
            "pdoc.web.DocServer.serve_forever", side_effect=KeyboardInterrupt
        ) as serve_forever:
            cli([str(here / "testdata" / "demopackage" / "_child_d.py")])
    assert open_browser.call_args[0][0].startswith("http://localhost")
    assert serve_forever.call_args == call()
    assert capsys.readouterr().out.startswith("pdoc server ready")


def test_cli_web_port_used(capsys):
    with patch("pdoc.web.DocServer", side_effect=OSError):
        with pytest.raises(SystemExit, match="1"):
            cli(["dataclasses"])
    assert "Cannot start web server" in capsys.readouterr().out


def test_api(tmp_path):
    assert pdoc(here / "testdata" / "demo_long.py").startswith("<!doctype html>")

    with pytest.raises(ValueError, match="No modules found matching spec"):
        with pytest.warns(UserWarning, match="Cannot find spec"):
            pdoc(here / "notfound.py")

    with pytest.raises(RuntimeError, match="Error importing"):
        pdoc(here / "testdata" / "import_err_simple.py")

    # temporarily insert syntax error - we don't leave it permanently to not confuse mypy, flake8 and black.
    f = here / "syntax_err" / "syntax_err.py"
    f.write_bytes(b"class")
    try:
        with pytest.raises(RuntimeError, match="Error importing"):
            pdoc(here / "syntax_err", output_directory=tmp_path)
    finally:
        f.write_bytes(b"# syntax error will be inserted by test here\n")


def test_patch_showwarnings(capsys, monkeypatch):
    monkeypatch.setattr(warnings, "showwarning", _nicer_showwarning)

    warnings.warn("test")
    assert capsys.readouterr().err.startswith("Warn: test (")

    warnings.warn("test", RuntimeWarning)
    assert capsys.readouterr().err == "Warn: test\n"

    warnings.warn("test", SyntaxWarning)
    assert capsys.readouterr().err.startswith("SyntaxWarning: test (")


def test_include_submodules_default(tmp_path):
    """Test that include_submodules='default' uses the original behavior."""
    from pdoc import render
    from pdoc.doc import Module

    render.configure(include_submodules="default")
    module = Module.from_name("test.testdata.public_submodules_test")
    submodule_names = {m.name for m in module.submodules}
    # Default: includes all non-underscore submodules
    assert "public_mod" in submodule_names
    assert "public_no_marker" in submodule_names
    assert "_private_mod" not in submodule_names

    # Reset
    Module.from_name.cache_clear()
    render.configure(include_submodules="default")


def test_include_submodules_tagged(tmp_path):
    """Test that include_submodules='tagged' imports all non-underscore and filters by @public."""
    from pdoc import render
    from pdoc.doc import Module

    render.configure(include_submodules="tagged")
    Module.from_name.cache_clear()
    module = Module.from_name("test.testdata.public_submodules_test")
    submodule_names = {m.name for m in module.submodules}
    # Tagged: includes only submodules with @public in docstring
    assert "public_mod" in submodule_names
    assert "public_no_marker" not in submodule_names
    assert "_private_mod" not in submodule_names

    # Reset
    Module.from_name.cache_clear()
    render.configure(include_submodules="default")


def test_include_submodules_all(tmp_path):
    """Test that include_submodules='all' imports all non-underscore submodules."""
    from pdoc import render
    from pdoc.doc import Module

    render.configure(include_submodules="all")
    Module.from_name.cache_clear()
    module = Module.from_name("test.testdata.public_submodules_test")
    submodule_names = {m.name for m in module.submodules}
    # All: includes all non-underscore submodules without filtering
    assert "public_mod" in submodule_names
    assert "public_no_marker" in submodule_names
    assert "_private_mod" not in submodule_names

    # Reset
    Module.from_name.cache_clear()
    render.configure(include_submodules="default")


def test_include_submodules_cli_tagged(tmp_path):
    """Test that --include-submodules=tagged CLI flag works end-to-end."""
    cli(
        [
            str(here / "testdata" / "public_submodules_test"),
            "--include-submodules",
            "tagged",
            "-o",
            str(tmp_path),
        ]
    )

    # Check that the main module was rendered
    assert (tmp_path / "public_submodules_test.html").exists()

    # Check that only public_mod was rendered (has @public)
    assert (tmp_path / "public_submodules_test" / "public_mod.html").exists()
    assert not (tmp_path / "public_submodules_test" / "public_no_marker.html").exists()
    assert not (tmp_path / "public_submodules_test" / "_private_mod.html").exists()


def test_include_submodules_cli_all(tmp_path):
    """Test that --include-submodules=all CLI flag works end-to-end."""
    cli(
        [
            str(here / "testdata" / "public_submodules_test"),
            "--include-submodules",
            "all",
            "-o",
            str(tmp_path),
        ]
    )

    # Check that the main module was rendered
    assert (tmp_path / "public_submodules_test.html").exists()

    # Check that both public modules were rendered (all non-underscore)
    assert (tmp_path / "public_submodules_test" / "public_mod.html").exists()
    assert (tmp_path / "public_submodules_test" / "public_no_marker.html").exists()
    assert not (tmp_path / "public_submodules_test" / "_private_mod.html").exists()


def test_include_submodules_cli_all_with_parent_all(tmp_path):
    """Test that --include-submodules=all works when parent module has __all__ defined.

    This is a regression test for the issue where __all__ in the parent module
    would prevent submodule discovery even with --include-submodules=all.
    """
    cli(
        [
            str(here / "testdata" / "public_submodules_test_with_all"),
            "--include-submodules",
            "all",
            "-o",
            str(tmp_path),
        ]
    )

    # Check that the main module was rendered
    assert (tmp_path / "public_submodules_test_with_all.html").exists()

    # Check that both public modules were rendered (all non-underscore)
    # even though they are NOT in the parent module's __all__
    assert (tmp_path / "public_submodules_test_with_all" / "public_mod.html").exists()
    assert (
        tmp_path / "public_submodules_test_with_all" / "public_no_marker.html"
    ).exists()
    assert not (
        tmp_path / "public_submodules_test_with_all" / "_private_mod.html"
    ).exists()
