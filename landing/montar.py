"""Monta la página pública en _site/: la landing, la demo de la app y el vídeo. Para verla: python -m http.server -d _site"""
import json, shutil, tomllib
from pathlib import Path

R = Path(__file__).resolve().parent.parent
S = R / "_site"
shutil.rmtree(S, ignore_errors=True)
(S / "demo").mkdir(parents=True)
shutil.copy(R / "landing/index.html", S)
for f in ("poso.mp4", "portada.jpg"):
    shutil.copy(R / "docs" / f, S)
# La demo es la app de verdad, sin servidor: enseña los reels de ejemplo
p = tomllib.loads((R / "plantilla.toml").read_text(encoding="utf-8"))
j = json.dumps(dict(acciones=p["acciones"], botones=p["botones"]), ensure_ascii=False).replace("<", "\\u003c")
app = (R / "web/index.html").read_text(encoding="utf-8")
(S / "demo/index.html").write_text(app.replace("</head>", f"<script>window.PLANTILLA={j}</script></head>", 1), encoding="utf-8")
print("Lista en", S)
