"""ASGI entry point: the Streamlit app plus the PWA files at the site root (a service worker must live at / to control /).
Streamlit has no built-in PWA support; st.App is its hook for extra routes. Run with `streamlit run asgi.py`."""
from pathlib import Path

import streamlit as st
from starlette.responses import FileResponse
from starlette.routing import Route

PWA = Path(__file__).parent / "pwa"


def serve(name: str, mime: str) -> Route:
    async def handler(request):
        return FileResponse(PWA / name, media_type=mime, headers={"Cache-Control": "no-cache"})
    return Route("/" + name, handler)


app = st.App("app.py", routes=[
    serve("manifest.webmanifest", "application/manifest+json"),
    serve("sw.js", "text/javascript"),
    serve("icon-192.png", "image/png"),
    serve("icon-512.png", "image/png"),
])
