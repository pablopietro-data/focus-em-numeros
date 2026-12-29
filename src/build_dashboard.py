#!/usr/bin/env python3
"""Injeta docs/data.json no template e gera o index.html do dashboard."""
import json, os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tpl = open(os.path.join(BASE, "src", "dashboard.template.html"), encoding="utf-8").read()
data = json.load(open(os.path.join(BASE, "docs", "data.json"), encoding="utf-8"))
saida = tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
    f.write(saida)
print("index.html:", len(saida), "bytes")
