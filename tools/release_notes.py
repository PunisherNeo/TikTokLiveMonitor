"""Imprime a seção do CHANGELOG.md da versão pedida (ex.: v1.6.0)."""
import re
import sys
from pathlib import Path

version = sys.argv[1].lstrip("vV")
text = Path(__file__).resolve().parent.parent.joinpath("CHANGELOG.md").read_text(encoding="utf-8")
match = re.search(rf"^## {re.escape(version)}\b.*?\n(.*?)(?=^## |\Z)", text, re.M | re.S)
sys.stdout.reconfigure(encoding="utf-8")
print(match.group(1).strip() if match else "Correções e melhorias.")
