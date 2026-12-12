from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from apps.core.templatetags.makron import num

PUBLIC = ["core:home", "core:industries", "core:how", "core:about", "core:contact"]
COMING = {"core:explore": 4, "core:login": 1, "core:register": 1}


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for name in PUBLIC:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'lang="en"')
                self.assertContains(response, "css/makron.css")

    def test_home_has_hero_and_sections(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'class="x-nav home"')
        self.assertContains(response, "media/hero.mp4")
        self.assertContains(response, "Shared Power. Greater Possibilities.")
        for section in ("fleet", "industries", "how-it-works", "why", "faq"):
            self.assertContains(response, f'id="{section}"')

    def test_other_pages_use_plain_nav_and_banner(self):
        response = self.client.get(reverse("core:about"))
        self.assertNotContains(response, 'class="x-nav home"')
        self.assertContains(response, 'class="x-banner tall"')
        self.assertContains(response, 'aria-current="page"')

    def test_industries_page_lists_all_industries_and_links_to_explore(self):
        response = self.client.get(reverse("core:industries"))
        self.assertContains(response, "Pharmaceuticals")
        self.assertContains(response, "Injection Molding")
        self.assertContains(response, reverse("core:explore") + "?industry=Garments%20%26%20Textile")

    def test_coming_soon_pages_name_their_phase(self):
        for name, phase in COMING.items():
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f"It arrives in Phase {phase}.")

    def test_unknown_page_is_404_with_site_layout(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)


class LanguageTests(TestCase):
    def tearDown(self):
        translation.activate(settings.LANGUAGE_CODE)

    def test_switch_to_bangla_and_back(self):
        response = self.client.post(reverse("set_language"), {"language": "bn", "next": reverse("core:how")})
        self.assertRedirects(response, reverse("core:how"), fetch_redirect_response=False)
        response = self.client.get(reverse("core:how"))
        self.assertContains(response, 'lang="bn"')
        self.assertContains(response, "যেভাবে কাজ করে")  # "How It Works"
        self.assertContains(response, ">English</button>")

        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        response = self.client.get(reverse("core:how"))
        self.assertContains(response, 'lang="en"')
        self.assertContains(response, ">বাংলা</button>")

    def test_bangla_digits_and_blocktranslate(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "bn"
        response = self.client.get(reverse("core:explore"))
        self.assertContains(response, "এটি ধাপ ৪-এ আসবে।")

    def test_num_filter(self):
        translation.activate("bn")
        self.assertEqual(num(2026), "২০২৬")
        translation.activate("en")
        self.assertEqual(num(2026), "2026")


class ThemeAndLayoutTests(TestCase):
    def test_theme_toggle_and_menu_are_present(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "data-theme-toggle")
        self.assertContains(response, 'data-burger aria-expanded="false" aria-controls="site-menu"')
        self.assertContains(response, 'id="site-menu" data-menu inert')
        self.assertContains(response, "logo-nav-dark.png")
        self.assertContains(response, "logo-nav-light.png")

    def test_set_language_form_has_csrf_token(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
