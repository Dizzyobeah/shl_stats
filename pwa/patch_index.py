"""Add pwa/head.html (PWA tags, and the script that keeps the chosen theme across pages) to Streamlit's own index.html.
Run at image build time as root: site-packages is read-only for the app user. Idempotent: a later run replaces the block."""
import pathlib
import re

START, END = "<!-- hockey-stats head -->", "<!-- /hockey-stats head -->"


def patch(html: str, tags: str) -> str:
    """The page with `tags` (between markers) just before </head>; an earlier block is replaced, not repeated."""
    html = re.sub(re.escape(START) + r".*?" + re.escape(END), "", html, flags=re.S)
    return html.replace("</head>", f"{START}{tags}{END}</head>", 1)


if __name__ == "__main__":
    import streamlit

    index = pathlib.Path(streamlit.__file__).parent / "static" / "index.html"
    index.write_text(patch(index.read_text(), (pathlib.Path(__file__).parent / "head.html").read_text()))
    print("patched", index)
