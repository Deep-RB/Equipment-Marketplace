import json

from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.assistant import bot
from apps.assistant.models import ChatLog
from apps.catalog.models import Category, Industry
from apps.machines.tests.helpers import category, machine, provider


def ask(client, message, context=None):
    response = client.post(reverse("assistant:chat"), json.dumps({"message": message, "context": context or {}}),
                           content_type="application/json")
    return response.json()


class BotTests(TestCase):
    """The rules alone (a port of the prototype's bot.ts)."""
    INDUSTRIES = list(bot.keywords()["sectors"])      # the eight sectors and "Other"
    PLACES = ["Dhaka", "Gazipur", "Chattogram"]

    def machines(self):
        base = {"brand": "", "model": "", "division": "Dhaka", "place": "", "mode": "onsite", "rating": None,
                "available_today": True}
        return [{**base, "id": 1, "name": "Juki Lockstitch", "industry": "Garments & Textile",
                 "category": "Industrial Sewing", "district": "Gazipur", "per_day": 300_000},
                {**base, "id": 2, "name": "Grain Dryer", "industry": "Food & Agro-processing", "category": "Drying",
                 "district": "Dhaka", "per_day": 900_000, "rating": 4.5}]

    def respond(self, text, context=None, lang="en"):
        return bot.respond(text, lang, context, self.machines(), self.INDUSTRIES, self.PLACES)

    def test_sector_and_category(self):
        answer = self.respond("I need a sewing machine for shirts")
        self.assertEqual(answer["outcome"], "matched")
        self.assertEqual([m["id"] for m in answer["machines"]], [1])
        self.assertEqual(answer["context"], {"industry": "Garments & Textile", "category": "Industrial Sewing"})

    def test_filters_carry_over_and_never_invent_a_match(self):
        first = self.respond("grain drying")
        answer = self.respond("in Gazipur under 5000 taka", first["context"])
        self.assertEqual(answer["outcome"], "none")
        self.assertIn("Gazipur", answer["reply"])
        self.assertIn("5,000", answer["reply"])

    def test_explore_link_keeps_filters(self):
        answer = self.respond("sewing in gazipur under 5000 tk")
        self.assertEqual(answer["links"][0]["to"], {"industry": "Garments & Textile", "category": "Industrial Sewing",
                                                     "location": "Gazipur", "max": 5000})

    def test_ambiguous_term_asks_which_sector(self):
        answer = self.respond("packaging")
        self.assertEqual(answer["outcome"], "clarify")
        self.assertTrue(answer["options"])

    def test_information_and_greeting(self):
        self.assertEqual(self.respond("I want to rent out my machine")["outcome"], "info")
        self.assertEqual(self.respond("hello")["outcome"], "info")
        self.assertEqual(self.respond("qwerty")["outcome"], "clarify")

    def test_bangla(self):
        answer = self.respond("আমার সেলাই মেশিন দরকার")
        self.assertEqual(answer["lang"], "bn")
        self.assertEqual(answer["outcome"], "matched")

    def test_redact(self):
        self.assertEqual(bot.redact("mail me at a@b.com or 01712-345678"), "mail me at [email] or [number]")
        self.assertEqual(len(bot.redact("x" * 600)), 200)

    def test_unknown_context_is_dropped(self):
        answer = self.respond("hello", {"industry": "<script>", "budget": "lots", "mode": "space"})
        self.assertEqual(answer["context"], {})


class EndpointTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company, name="Juki Lockstitch", category=category("Industrial Sewing"))

    def test_answer_links_to_explore_with_ids(self):
        data = ask(self.client, "I need machines for garment production")
        self.assertEqual(data["outcome"], "matched")
        self.assertIn("Juki Lockstitch", data["html"])
        self.assertTrue(data["explore"])
        industry = Industry.objects.get(name="Garments & Textile")
        self.assertEqual(data["links"][0]["href"], reverse("core:explore") + f"?industry={industry.pk}")
        data = ask(self.client, "sewing", data["context"])
        sewing = Category.objects.get(name="Industrial Sewing")
        self.assertIn(f"category={sewing.pk}", data["links"][0]["href"])

    def test_log_keeps_no_account_and_masks_details(self):
        self.client.force_login(make_user(User.Role.RENTER, email="r@example.com"))
        ask(self.client, "call 01712345678 about sewing")
        log = ChatLog.objects.get()
        self.assertEqual(log.query, "call [number] about sewing")
        self.assertEqual((log.industry, log.outcome, log.results), ("Garments & Textile", "matched", 1))
        self.assertFalse(any(f.name in ("user", "ip") for f in ChatLog._meta.fields))

    def test_empty_message_and_csrf(self):
        response = self.client.post(reverse("assistant:chat"), "{}", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        strict = Client(enforce_csrf_checks=True)
        response = strict.post(reverse("assistant:chat"), json.dumps({"message": "hi"}), content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(reverse("assistant:chat")).status_code, 405)

    def test_widget_for_visitors_not_administrators(self):
        self.assertContains(self.client.get(reverse("core:home")), "data-assistant")
        admin = make_user(User.Role.ADMIN, email="admin@example.com")
        self.client.force_login(admin)
        self.assertNotContains(self.client.get(reverse("core:home")), "data-assistant")

    def test_admin_page(self):
        ask(self.client, "sewing")
        ask(self.client, "qwerty")
        self.client.force_login(make_user(User.Role.ADMIN, email="admin@example.com"))
        page = self.client.get(reverse("workspace:admin", args=["chat"]))
        self.assertContains(page, "Rule-based assistant. No AI service is connected.")
        self.assertContains(page, "Machines recommended")
        self.assertContains(page, "Asked a follow-up")
        self.assertContains(page, "qwerty")
