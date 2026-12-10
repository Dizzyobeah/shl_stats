"""Add the PWA tags (head.html) to Streamlit's own index.html, which has no manifest link.
Run once at image build time as root: site-packages is read-only for the app user. Idempotent."""
import pathlib

import streamlit

index = pathlib.Path(streamlit.__file__).parent / "static" / "index.html"
html = index.read_text()
if "manifest.webmanifest" not in html:
    tags = (pathlib.Path(__file__).parent / "head.html").read_text()
    index.write_text(html.replace("</head>", tags + "</head>", 1))
print("patched", index)
