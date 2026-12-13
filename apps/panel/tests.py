import shutil
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.catalog.models import Category, Industry
from apps.companies.demo import sample_pdf
from apps.companies.models import Company, Document
from apps.content.models import Faq, HeroPill, PageBanner, SiteSettings

TEMP = tempfile.mkdtemp(prefix="makron-test-")


@override_settings(PRIVATE_MEDIA_ROOT=TEMP, MEDIA_ROOT=TEMP)
class PanelTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP, ignore_errors=True)

    def setUp(self):
        self.admin = make_user(User.Role.ADMIN)
        self.provider = make_user(User.Role.PROVIDER)
        self.client.force_login(self.admin)


class AccessTests(PanelTestCase):
    def test_django_default_admin_is_off(self):
        self.assertEqual(self.client.get("/django-admin/").status_code, 404)

    def test_panel_pages_load_for_administrators(self):
        for section in ("categories", "content", "settings", "users"):
            self.assertEqual(self.client.get(f"/admin/{section}/").status_code, 200, section)
        for tab in ("pills", "features", "steps", "reasons", "faq", "banners"):
            self.assertEqual(self.client.get(f"/admin/content/?tab={tab}").status_code, 200, tab)
        self.assertEqual(self.client.get(reverse("panel:item_new", args=["faq"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("panel:user_new")).status_code, 200)

    def test_other_roles_are_kept_out(self):
        self.client.force_login(self.provider)
        faq = Faq.objects.first()
        for url in ("/admin/content/", "/admin/settings/", reverse("panel:item", args=["faq", faq.pk]),
                    reverse("panel:user_new"), reverse("panel:user", args=[self.admin.pk])):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.post(reverse("panel:item_delete", args=["faq", faq.pk]))
        self.assertTrue(Faq.objects.filter(pk=faq.pk).exists())


class ContentTests(PanelTestCase):
    def test_seeded_content_shows_on_the_home_page(self):
        self.assertTrue(Faq.objects.exists())
        response = self.client.get("/")
        self.assertContains(response, Faq.objects.first().question)
        self.assertContains(response, HeroPill.objects.first().label)

    def test_editing_an_faq_changes_the_site_in_both_languages(self):
        faq = Faq.objects.first()
        url = reverse("panel:item", args=["faq", faq.pk])
        response = self.client.post(url, {"question": "Is it free to list?", "question_bn": "তালিকা করা কি বিনামূল্যে?",
                                          "answer": "Yes.", "answer_bn": "হ্যাঁ।", "order": 1, "is_active": "on"})
        self.assertRedirects(response, "/admin/content/?tab=faq")
        self.assertContains(self.client.get("/how-it-works/"), "Is it free to list?")
        self.client.cookies["makron_lang"] = "bn"
        self.assertContains(self.client.get("/how-it-works/"), "তালিকা করা কি বিনামূল্যে?")

    def test_bangla_falls_back_to_english(self):
        Faq.objects.create(question="Only English here", answer="A", order=0)
        self.client.cookies["makron_lang"] = "bn"
        self.assertContains(self.client.get("/how-it-works/"), "Only English here")

    def test_hidden_entries_are_not_shown(self):
        faq = Faq.objects.first()
        faq.is_active = False
        faq.save()
        self.assertNotContains(self.client.get("/how-it-works/"), faq.question)

    def test_add_and_delete_a_hero_button(self):
        self.client.post(reverse("panel:item_new", args=["pills"]),
                         {"label": "Read the guide", "text": "All about MAKRON.", "url": "/about/", "order": 99,
                          "is_active": "on"})
        pill = HeroPill.objects.get(label="Read the guide")
        self.assertContains(self.client.get("/"), "Read the guide")
        self.client.post(reverse("panel:item_delete", args=["pills", pill.pk]))
        self.assertFalse(HeroPill.objects.filter(pk=pill.pk).exists())

    def test_links_must_be_a_site_page_or_web_address(self):
        response = self.client.post(reverse("panel:item_new", args=["pills"]),
                                    {"label": "X", "text": "Y", "url": "javascript:alert(1)", "order": 1})
        self.assertContains(response, "Start with /")
        self.assertFalse(HeroPill.objects.filter(label="X").exists())

    def test_banners_are_edited_not_added_or_deleted(self):
        banner = PageBanner.objects.get(page="about")
        self.assertEqual(self.client.get(reverse("panel:item_new", args=["banners"])).status_code, 404)
        self.client.post(reverse("panel:item_delete", args=["banners", banner.pk]))
        self.assertTrue(PageBanner.objects.filter(pk=banner.pk).exists())
        self.client.post(reverse("panel:item", args=["banners", banner.pk]),
                         {"headline": "Built for factories", "image": "fleet"})
        self.assertContains(self.client.get("/about/"), "Built for factories")

    def test_uploaded_pictures_must_be_images(self):
        banner = PageBanner.objects.get(page="about")
        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        response = self.client.post(reverse("panel:item", args=["banners", banner.pk]),
                                    {"headline": "H", "image": "fleet", "photo": fake})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PageBanner.objects.get(pk=banner.pk).photo)

    def test_admin_settings_page_has_account_and_platform_settings(self):
        page = self.client.get("/admin/settings/")
        for text in ("Account information", "Platform settings", "New listings need admin approval",
                     "Cancellation Policy", "Contact email", "Save changes"):
            self.assertContains(page, text)
        self.assertContains(page, "No refund is automatic or guaranteed.")

    def test_platform_settings_need_a_cancellation_policy(self):
        response = self.client.post("/admin/settings/", {"form": "platform", "machines_need_approval": "False",
                                                         "cancellation_policy": " "})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(SiteSettings.load().machines_need_approval)
        self.client.post("/admin/settings/", {"form": "platform", "machines_need_approval": "False",
                                              "cancellation_policy": "Ask first."})
        self.assertFalse(SiteSettings.load().machines_need_approval)
        self.assertEqual(SiteSettings.load().cancellation_policy, "Ask first.")

    def test_account_form_on_the_settings_page_still_works(self):
        self.client.post("/admin/settings/", {"form": "profile", "name": "Chief Admin", "phone": self.admin.phone or ""})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.name, "Chief Admin")

    def test_platform_settings_change_the_footer_and_contact_page(self):
        response = self.client.post("/admin/settings/", {"form": "platform", "machines_need_approval": "True",
                                                         "cancellation_policy": "Agreed terms apply.",
                                                         "contact_email": "hello@factory.example",
                                                         "contact_phone": "+880 1700-000000",
                                                         "footer_text": "Machines for everyone."})
        self.assertRedirects(response, "/admin/settings/#platform", fetch_redirect_response=False)
        self.assertEqual(SiteSettings.load().contact_email, "hello@factory.example")
        page = self.client.get("/contact/")
        self.assertContains(page, "hello@factory.example")
        self.assertContains(page, "+880 1700-000000")
        self.assertContains(page, "Machines for everyone.")


class CatalogTests(PanelTestCase):
    def test_add_industry_and_category(self):
        self.client.post(reverse("panel:item_new", args=["industries"]),
                         {"name": "Leather", "name_bn": "চামড়া", "icon": "textile", "order": 5, "is_active": "on"})
        leather = Industry.objects.get(name="Leather")
        self.client.post(reverse("panel:item_new", args=["categories"]),
                         {"industry": leather.pk, "name": "Tanning", "order": 1, "is_active": "on"})
        self.assertTrue(Category.objects.filter(industry=leather, name="Tanning").exists())
        page = self.client.get("/industries/")
        self.assertContains(page, "Leather")
        self.assertContains(page, "Tanning")

    def test_categories_page_adds_a_subcategory_like_the_prototype(self):
        plastics = Industry.objects.get(name="Plastics")
        page = self.client.get("/admin/categories/")
        self.assertContains(page, "Add category")
        self.assertContains(page, "Subcategory")
        response = self.client.post("/admin/categories/", {"action": "add_category", "industry": plastics.pk,
                                                           "name": "Blow Moulding"})
        self.assertRedirects(response, "/admin/categories/")
        self.assertTrue(Category.objects.filter(industry=plastics, name="Blow Moulding").exists())
        response = self.client.post("/admin/categories/", {"action": "add_category", "industry": plastics.pk,
                                                           "name": "blow moulding"})
        self.assertContains(response, "This industry already has that category.")
        response = self.client.post("/admin/categories/", {"action": "add_category", "industry": "", "name": ""})
        self.assertContains(response, "This field is required.", count=2)

    def test_an_industry_in_use_cannot_be_deleted_but_can_be_hidden(self):
        plastics = Industry.objects.get(name="Plastics")
        Company.objects.create(user=self.provider, name="P Co", industry=plastics, reg_no="R-1", caab_applicable="no",
                               address="A", district="D", contact="C", phone="01712345678", email="p@example.com")
        response = self.client.post(reverse("panel:item_delete", args=["industries", plastics.pk]), follow=True)
        self.assertContains(response, "cannot be deleted")
        self.client.post(reverse("panel:item", args=["industries", plastics.pk]),
                         {"name": "Plastics", "icon": "plastics", "order": 70})  # is_active left off
        self.assertNotContains(self.client.get("/industries/"), "Injection Molding")

    def test_company_form_offers_only_shown_industries(self):
        Industry.objects.filter(name="Cement").update(is_active=False)
        self.client.force_login(self.provider)
        response = self.client.get("/owner/company-profile/")
        self.assertNotContains(response, ">Cement<")
        self.assertContains(response, ">Plastics<")


class UserManagementTests(PanelTestCase):
    def test_create_account_and_email_a_password_link(self):
        response = self.client.post(reverse("panel:user_new"), {
            "name": "New Renter", "email": "New.Renter@Example.com", "phone": "01812345678", "role": "renter",
            "email_verified": "on", "send_link": "on"})
        person = User.objects.get(email="new.renter@example.com")
        self.assertRedirects(response, reverse("panel:user", args=[person.pk]))
        self.assertFalse(person.has_usable_password())
        self.assertTrue(person.email_verified)
        self.assertEqual(mail.outbox[-1].to, ["new.renter@example.com"])
        link = next(line for line in mail.outbox[-1].body.splitlines() if "/password-reset/" in line).strip()
        self.client.logout()
        response = self.client.get(link, follow=True)
        self.assertContains(response, "new_password1")

    def test_duplicate_email_is_refused(self):
        response = self.client.post(reverse("panel:user_new"), {"name": "X", "email": "PROVIDER@example.com",
                                                                "role": "renter"})
        self.assertContains(response, "already exists")

    def test_edit_account(self):
        url = reverse("panel:user", args=[self.provider.pk])
        self.client.post(url, {"name": "Renamed", "email": self.provider.email, "phone": "01712345678",
                               "role": "renter", "email_verified": "on", "is_active": "on"})
        self.provider.refresh_from_db()
        self.assertEqual((self.provider.name, self.provider.role), ("Renamed", "renter"))
        self.assertTrue(self.provider.is_active)

    def test_someone_with_a_company_cannot_become_an_administrator(self):
        Company.objects.create(user=self.provider, name="P Co", industry=Industry.objects.first(), reg_no="R-2",
                               caab_applicable="no", address="A", district="D", contact="C", phone="01712345678",
                               email="p@example.com")
        response = self.client.post(reverse("panel:user", args=[self.provider.pk]),
                                    {"name": "P", "email": self.provider.email, "role": "admin", "is_active": "on"})
        self.assertContains(response, "Only providers and renters have companies")

    def test_administrators_cannot_lock_themselves_out(self):
        url = reverse("panel:user", args=[self.admin.pk])
        self.client.post(url, {"name": "Me", "email": self.admin.email, "role": "renter"})  # role and active ignored
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, "admin")
        self.assertTrue(self.admin.is_active)
        self.client.post(reverse("panel:user_delete", args=[self.admin.pk]))
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_another_administrator_can_be_removed(self):
        other = make_user(User.Role.ADMIN, email="other-admin@example.com")
        self.client.post(reverse("panel:user_delete", args=[other.pk]))
        self.assertFalse(User.objects.filter(pk=other.pk).exists())

    def test_delete_account_removes_company_and_files(self):
        import os
        company = Company.objects.create(user=self.provider, name="P Co", industry=Industry.objects.first(),
                                         reg_no="R-3", caab_applicable="no", address="A", district="D", contact="C",
                                         phone="01712345678", email="p@example.com")
        data = sample_pdf("x")
        doc = Document(company=company, doc_type="registration", original_name="a.pdf",
                       content_type="application/pdf", size=len(data))
        doc.file.save("a.pdf", SimpleUploadedFile("a.pdf", data), save=True)
        path = doc.file.path
        self.client.post(reverse("panel:user_delete", args=[self.provider.pk]))
        self.assertFalse(User.objects.filter(pk=self.provider.pk).exists())
        self.assertFalse(Company.objects.exists())
        self.assertFalse(os.path.exists(path))


class CompanyByAdminTests(PanelTestCase):
    def data(self, **changes):
        data = {"name": "Admin Made Ltd", "industry": Industry.objects.get(name="Plastics").pk, "reg_no": "C-777",
                "caab_applicable": "no", "address": "Plot 7", "district": "Dhaka", "contact": "C", "phone": "01712345678",
                "email": "a@example.com"}
        data.update(changes)
        return {f"co-{k}": v for k, v in data.items()}

    def test_add_and_edit_company_on_behalf_keeps_status(self):
        url = reverse("panel:company_form", args=[self.provider.pk])
        self.client.post(url, self.data())
        company = Company.objects.get(user=self.provider)
        self.assertEqual(company.events.last().note, "Company details added by an administrator")
        Company.objects.filter(pk=company.pk).update(status=Company.Status.VERIFIED)
        self.client.post(url, self.data(address="Plot 8"))
        company.refresh_from_db()
        self.assertEqual((company.address, company.status), ("Plot 8", Company.Status.VERIFIED))
        self.assertEqual(company.events.last().note, "Details edited by an administrator")

    def test_admin_uploads_and_removes_a_document(self):
        self.client.post(reverse("panel:company_form", args=[self.provider.pk]), self.data())
        company = Company.objects.get(user=self.provider)
        url = reverse("companies:detail", args=[company.pk])
        upload = SimpleUploadedFile("cert.pdf", sample_pdf("x"))
        self.client.post(url, {"action": "doc_upload", "doc-doc_type": "registration", "doc-file": upload})
        doc = company.documents.get()
        self.client.post(url, {"action": "doc_delete", "document": doc.pk})
        self.assertFalse(company.documents.exists())
