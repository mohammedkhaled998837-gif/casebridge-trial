import pytest

from casebridge import intakes
from casebridge.errors import CasebridgeError
from casebridge.screen import Screen


def test_screen_day_preview_token_and_staff(clinic, tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    page = screen.page()
    assert "Clinic day" in page and screen.token in page
    with pytest.raises(CasebridgeError, match="form token"):
        screen.handle("/staff", {"name": "Ana", "role": "attorney", "languages": "en"})
    form = {"token": screen.token, "name": "Ana Ruiz", "role": "attorney", "languages": "en"}
    assert "staff id=1" in screen.handle("/staff", form)
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
    )
    assert "nothing applied" in screen.handle(
        "/import-preview", {"token": screen.token, "text": text}
    )
    assert intakes.list_persons(screen.store) == []
    applied = screen.handle("/import-apply", {"token": screen.token})
    assert "imported=1" in applied and "applied=True" in applied
    # Same file again through preview/apply is rejected, never doubled.
    screen.handle("/import-preview", {"token": screen.token, "text": text})
    with pytest.raises(CasebridgeError, match="already applied"):
        screen.handle("/import-apply", {"token": screen.token})
    assert len(intakes.list_persons(screen.store)) == 1
    screen.store.close()


def test_screen_preview_shows_rows_errors_and_encoding_choice(clinic, tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "screen2.db"), str(choices))
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        "Mona Ali,ar,,1500,mona@example.org\n"
    )
    preview = screen.handle("/import-preview", {"token": screen.token, "text": text})
    assert "Sam Lee" in preview and "duplicate" in preview and "line 3" in preview
    assert "cell 'household_size': is empty" in preview
    assert "nothing applied" in preview
    arabic = "full_name,language,household_size,monthly_income_cents\nمنى علي,ar,2,1500\n"
    raw = arabic.encode("windows-1256").decode("utf-8", "surrogateescape")
    with pytest.raises(CasebridgeError, match="Windows-1256"):
        screen.handle("/import-preview", {"token": screen.token, "text": raw})
    preview = screen.handle(
        "/import-preview", {"token": screen.token, "text": raw, "encoding": "windows-1256"}
    )
    assert "منى علي" in preview
    screen.store.close()


def test_screen_preview_runs_same_validation_as_apply(clinic, tmp_path):
    """Breaker: preview must not say errors none then apply fail."""
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "screen3.db"), str(choices))
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        " sam lee ,en,3,2100,SAM@example.org\n"
        "Mona Ali,ar,many,lots,mona@example.org\n"
    )
    preview = screen.handle("/import-preview", {"token": screen.token, "text": text})
    assert "errors: none" not in preview
    assert "line 3" in preview and "duplicate" in preview
    assert "line 4, cell 'household_size': write a whole number, not 'many'" in preview
    assert intakes.list_persons(screen.store) == []  # preview applied nothing
    applied = screen.handle("/import-apply", {"token": screen.token})
    assert "imported=1" in applied and "failed=2" in applied
    # Reordered header, empty optional contact first: no false error.
    reordered = (
        "contact,monthly_income_cents,household_size,language,full_name\n,1500,2,ar,Mona Ali\n"
    )
    preview = screen.handle("/import-preview", {"token": screen.token, "text": reordered})
    assert "errors: none" in preview, preview
    screen.store.close()


def test_screen_handler_paths_are_disjoint():
    # Dispatch tries each handler in turn; that is only sound while
    # no two handlers claim the same path.
    import ast
    from pathlib import Path

    claimed: dict[str, str] = {}
    for module in sorted(Path("src/casebridge").glob("screen_*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in tree.body:
            if not (isinstance(node, ast.FunctionDef) and node.name.startswith("handle_")):
                continue
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Tuple)
                    and sub.elts
                    and isinstance(sub.elts[0], ast.Constant)
                    and isinstance(sub.elts[0].value, str)
                    and sub.elts[0].value.startswith("/")
                ):
                    path = sub.elts[0].value
                    assert path not in claimed, f"{path} claimed by {claimed[path]} and {node.name}"
                    claimed[path] = node.name
                if (
                    isinstance(sub, ast.Compare)
                    and isinstance(sub.left, ast.Name)
                    and sub.left.id == "path"
                    and len(sub.comparators) == 1
                    and isinstance(sub.comparators[0], ast.Constant)
                    and isinstance(sub.comparators[0].value, str)
                ):
                    path = sub.comparators[0].value
                    assert path not in claimed, f"{path} claimed by {claimed[path]} and {node.name}"
                    claimed[path] = node.name
    assert len(claimed) == 65
