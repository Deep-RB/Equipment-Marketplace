"""Phase 10: the shared widgets (Select2, DataTables, FullCalendar, flatpickr)
and the Bangla polish that goes with them."""
import json
import re
from pathlib import Path

from django.conf import settings
from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from apps.core.vendor import LIBRARIES, wanted, words
from apps.trust.forms import ReviewForm
from apps.trust.models import SCORES


def json_script(response, element_id):
    match = re.search(rf'<script id="{element_id}" type="application/json">(.*?)</script>', response.content.decode(), re.S)
    return json.loads(match.group(1)) if match else None


class VendorRegistryTests(TestCase):
    def test_every_file_is_pinned_with_sri_on_cdnjs(self):
        for name, lib in LIBRARIES.items():
            for part in ("css", "js"):
                for url, integrity in lib.get(part, []):
                    with self.subTest(file=url):
                        self.assertTrue(url.startswith("https://cdnjs.cloudflare.com/ajax/libs/"))
                        self.assertRegex(url, r"/\d+\.\d+")          # a fixed version, never "latest"
                        self.assertTrue(integrity.startswith("sha512-"))

    def test_wanted_puts_dependencies_first_once(self):
        libs = wanted({"uses_datatables": True, "uses_select2": True})
        self.assertEqual(libs, [LIBRARIES["jquery"], LIBRARIES["select2"], LIBRARIES["datatables"]])
        self.assertEqual(wanted({}), [])

    def test_vendor_tag_writes_checked_tags(self):
        template = Template('{% load makron %}{% vendor "css" %}|{% vendor "js" %}')
        css, js = template.render(Context({"uses_calendar": True, "uses_datepicker": True})).split("|")
        self.assertIn("flatpickr.min.css", css)
        self.assertIn('integrity="sha512-', css)
        self.assertIn('crossorigin="anonymous"', css)
        self.assertIn("fullcalendar/6.1.22/index.global.min.js", js)
        self.assertIn("flatpickr/4.6.13/l10n/bn.min.js", js)
        self.assertIn(" defer>", js)
        self.assertNotIn("jquery", js)

    def test_words_follow_the_language(self):
        with translation.override("bn"):
            bn = words()
        self.assertEqual(bn["calendar"]["month"], "মাস")
        self.assertNotEqual(bn["select2"]["noResults"], "No results found")
        self.assertEqual(words()["date"]["choose"], "Choose a date")

    def test_table_sort_hints_use_the_names_datatables_2_reads(self):
        aria = words()["dt"]["aria"]
        self.assertEqual(set(aria) - {"paginate"}, {"orderable", "orderableReverse", "orderableRemove"})
        with translation.override("bn"):
            self.assertEqual(words()["dt"]["aria"]["orderable"], ": সাজাতে চাপুন")


class PageWiringTests(TestCase):
    def test_every_page_carries_the_widget_words_libraries_and_ui_js(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "js/ui.js")
        self.assertEqual(json_script(response, "ui-text")["calendar"]["list"], "List")
        self.assertEqual(set(json_script(response, "vendor-libs")), set(LIBRARIES))

    def test_bangla_page_gets_bangla_widget_words(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "bn"
        response = self.client.get(reverse("core:home"))
        texts = json_script(response, "ui-text")
        self.assertEqual(texts["calendar"]["today"], "আজ")
        self.assertEqual(texts["date"]["choose"], "তারিখ বেছে নিন")

    def test_library_styles_come_before_makrons_so_the_theme_wins(self):
        page = Template('{% load makron static %}{% vendor "css" %}<link rel="stylesheet" href="{% static \'css/makron.css\' %}">')
        rendered = page.render(Context({"uses_datatables": True}))
        self.assertLess(rendered.index("dataTables.dataTables.min.css"), rendered.index("css/makron.css"))
        base = Path(settings.BASE_DIR, "templates", "base.html").read_text(encoding="utf-8")
        self.assertLess(base.index('{% vendor "css" %}'), base.index("css/makron.css"))
        self.assertLess(base.index("{% block scripts %}"), base.index("js/ui.js"))


class BanglaPolishTests(TestCase):
    def test_review_scores_use_bangla_digits(self):
        with translation.override("bn"):
            html = str(ReviewForm()[SCORES[0]])
        self.assertIn(">৫</option>", html)
        self.assertNotIn(">5</option>", html)
        self.assertIn('value="5"', html)                         # the value sent stays a plain number
        self.assertIn(">5</option>", str(ReviewForm()[SCORES[0]]))

    def test_no_template_uses_a_multi_line_hash_comment(self):
        # Django's {# #} ends at the line; a longer one prints on the page. Use {% comment %}.
        for path in Path(settings.BASE_DIR, "templates").rglob("*.html"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                opened = line.rfind("{#")
                with self.subTest(template=str(path), line=number):
                    self.assertTrue(opened == -1 or "#}" in line[opened:], line.strip())

    def test_history_and_sizes_use_bangla_digits(self):
        from datetime import datetime, timezone
        template = Template('{% load makron %}{{ when|date:"j M Y, H:i"|num }} · {{ size|filesizeformat|num }} · {{ year|default:"—"|num }}')
        with translation.override("bn"):
            text = template.render(Context({"when": datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc), "size": 770, "year": 2016}))
        self.assertNotRegex(text, r"[0-9]")
        self.assertIn("২০১৬", text)

    def test_withdraw_question_reads_naturally_in_bangla(self):
        with translation.override("bn"):
            text = Template('{% load i18n %}{% blocktranslate with code="PRP-2026-074" %}Withdraw {{ code }}?{% endblocktranslate %}').render(Context())
        self.assertEqual(text, "PRP-2026-074 প্রত্যাহার করবেন?")
