"""Run page_check.py on a draft as if it sat at the real page's location (no files written)."""
import pathlib
import runpy
import sys

checker, draft, docs_root, swat_repo, commit, real_page = sys.argv[1:7]
draft_text = pathlib.Path(draft).read_text(encoding="utf-8")
target = pathlib.Path(real_page).resolve()
_orig = pathlib.Path.read_text


def patched(self, *a, **k):
    if self.resolve() == target:
        return draft_text
    return _orig(self, *a, **k)


pathlib.Path.read_text = patched
sys.argv = [checker, docs_root, swat_repo, commit, real_page]
runpy.run_path(checker, run_name="__main__")
