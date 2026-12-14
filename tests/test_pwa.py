import importlib.util
import pathlib

_spec = importlib.util.spec_from_file_location("patch_index", pathlib.Path(__file__).parent.parent / "pwa" / "patch_index.py")
patch_index = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(patch_index)


def test_patch_puts_the_tags_in_the_head_once_and_replaces_an_earlier_patch():
    page = "<html><head><title>x</title></head><body></body></html>"
    once = patch_index.patch(page, "<b>v1</b>")
    assert once.count("<b>v1</b>") == 1 and once.index("<b>v1</b>") < once.index("</head>")
    again = patch_index.patch(once, "<b>v2</b>")
    assert "<b>v1</b>" not in again and again.count("<b>v2</b>") == 1 and patch_index.patch(again, "<b>v2</b>") == again


def test_head_keeps_the_chosen_theme_under_one_key_for_every_page():
    head = (pathlib.Path(__file__).parent.parent / "pwa" / "head.html").read_text()
    assert "stActiveTheme-/$1" in head and "Storage.prototype" in head
