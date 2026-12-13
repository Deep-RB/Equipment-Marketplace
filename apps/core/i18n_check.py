"""Find interface strings that have no Bangla translation yet.

Looks at {% translate "..." %} / {% blocktranslate %} in templates and _("...") in
Python files under apps/, and compares them with locale/bn.txt + bn_extra.txt.
Used by the test suite and by `manage.py check_bn`.
"""
import ast
import re
from pathlib import Path

from django.conf import settings

from .i18n import read_pairs

TRANS_TAG = re.compile(r"""{%\s*translate\s+(["'])(.+?)\1""")
BLOCK_TAG = re.compile(r"{%\s*blocktranslate(?:\s[^%]*)?%}(.*?){%\s*endblocktranslate\s*%}", re.S)
BLOCK_VAR = re.compile(r"{{\s*(\w+)\s*}}")
GETTEXT_NAMES = {"_", "gettext", "gettext_lazy", "pgettext", "ngettext"}


def template_strings(root):
    found = set()
    for path in [*Path(root).rglob("*.html"), *Path(root).rglob("*.txt")]:
        text = path.read_text(encoding="utf-8")
        found.update(m.group(2) for m in TRANS_TAG.finditer(text))
        for m in BLOCK_TAG.finditer(text):
            found.add(BLOCK_VAR.sub(r"%(\1)s", " ".join(m.group(1).split())))
    return found


def python_strings(root):
    found = set()
    for path in Path(root).rglob("*.py"):
        if "migrations" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in GETTEXT_NAMES
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.add(node.args[0].value)
    return found


def data_strings():
    """Names shown through {% translate variable %} (industries and categories)."""
    from .constants import INDUSTRIES
    found = set(INDUSTRIES)
    for categories in INDUSTRIES.values():
        found.update(categories)
    return found


def missing_translations():
    base = Path(settings.BASE_DIR)
    wanted = template_strings(base / "templates") | python_strings(base / "apps") | data_strings()
    for app_templates in (base / "apps").glob("*/templates"):
        wanted |= template_strings(app_templates)
    have = read_pairs()
    return sorted(s for s in wanted if s not in have)
