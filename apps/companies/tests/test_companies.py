import shutil
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Industry
from apps.accounts.tests.helpers import PASSWORD, make_user
from apps.companies import services
from apps.companies.demo import sample_pdf
from apps.companies.models import Company, Document, Event

TEMP = tempfile.mkdtemp(prefix="makron-test-")
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


def company_data(**changes):
    data = {"name": "Test Works Ltd", "industry": Industry.objects.get(name="Plastics").pk, "business_category": "Moulding", "reg_no": "C-12345",
            "license_no": "TL-9", "caab_applicable": "no", "caab_no": "", "address": "Plot 1, BSCIC", "division": "Dhaka",
            "district": "Gazipur", "city": "Tongi", "contact": "Test Person", "phone": "01712345678",
            "email": "info@test-works.example", "website": "", "founded": "2010", "specializations": "", "description": ""}
    data.update(changes)
    return {f"co-{k}": v for k, v in data.items()} | {"form": "details"}


def make_company(user, status=Company.Status.UNVERIFIED, reg_no=None, **extra):
    fields = {"name": f"{user.name} Co", "industry": Industry.objects.get(name="Plastics"), "caab_applicable": "no", "address": "Somewhere 1",
              "district": "Dhaka", "contact": user.name, "phone": "01712345678", "email": user.email}
    return Company.objects.create(user=user, reg_no=reg_no or f"REG-{user.pk}", status=status, **(fields | extra))


def add_document(company, doc_type=Document.Type.REGISTRATION, review=Document.Review.PENDING):
    data = sample_pdf("test")
    document = Document(company=company, doc_type=doc_type, original_name="cert.pdf", content_type="application/pdf",
                        size=len(data), review=review)
    document.file.save("cert.pdf", SimpleUploadedFile("cert.pdf", data), save=True)
    return document


@override_settings(PRIVATE_MEDIA_ROOT=TEMP, MEDIA_ROOT=TEMP)
class CompanyTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP, ignore_errors=True)

    def setUp(self):
        self.provider = make_user(User.Role.PROVIDER)
        self.renter = make_user(User.Role.RENTER)
        self.admin = make_user(User.Role.ADMIN)


class ProfileTests(CompanyTestCase):
    url = "/owner/company-profile/"

    def test_new_company_form_is_prefilled_from_the_account(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url)
        self.assertContains(response, "Company Details")
        self.assertContains(response, 'value="provider@example.com"')
        self.assertContains(response, "Your company is not verified")

    def test_saving_details_creates_the_company_and_history(self):
        self.client.force_login(self.provider)
        response = self.client.post(self.url, company_data())
        self.assertRedirects(response, self.url)
        company = Company.objects.get(user=self.provider)
        self.assertEqual(company.name, "Test Works Ltd")
        self.assertEqual(company.status, Company.Status.UNVERIFIED)
        self.assertEqual(company.events.get().note, "Company profile created")

    def test_registration_number_is_unique_ignoring_case(self):
        make_company(self.renter, reg_no="C-12345")
        self.client.force_login(self.provider)
        response = self.client.post(self.url, company_data(reg_no="c-12345"))
        self.assertContains(response, "already used by another company")
        self.assertFalse(Company.objects.filter(user=self.provider).exists())

    def test_caab_number_needed_only_when_caab_applies(self):
        self.client.force_login(self.provider)
        response = self.client.post(self.url, company_data(caab_applicable="yes", caab_no=""))
        self.assertContains(response, "Enter a valid CAAB number")
        self.client.post(self.url, company_data(caab_applicable="no", caab_no="SHOULD-GO"))
        self.assertEqual(Company.objects.get(user=self.provider).caab_no, "")

    def test_caab_certificate_becomes_required(self):
        company = make_company(self.provider, caab_applicable="yes", caab_no="CAAB-1")
        self.assertEqual(company.required_doc_types(), [Document.Type.REGISTRATION, Document.Type.CAAB])

    def test_upload_needs_company_details_first(self):
        self.client.force_login(self.provider)
        upload = SimpleUploadedFile("c.pdf", sample_pdf("x"), content_type="application/pdf")
        response = self.client.post(self.url, {"form": "upload", "doc-doc_type": "registration", "doc-file": upload}, follow=True)
        self.assertContains(response, "Save your company details first")
        self.assertFalse(Document.objects.exists())

    def test_upload_accepts_real_pdf_and_png(self):
        company = make_company(self.provider)
        self.client.force_login(self.provider)
        for name, data, kind in (("cert.pdf", sample_pdf("x"), "application/pdf"), ("photo.PNG", PNG, "image/png")):
            upload = SimpleUploadedFile(name, data, content_type="application/octet-stream")
            self.client.post(self.url, {"form": "upload", "doc-doc_type": "registration", "doc-file": upload})
        self.assertEqual(sorted(company.documents.values_list("content_type", flat=True)), ["application/pdf", "image/png"])

    def test_upload_refuses_files_that_are_not_what_they_claim(self):
        make_company(self.provider)
        self.client.force_login(self.provider)
        for name, data in (("fake.pdf", b"<html><script>alert(1)</script>"), ("doc.exe", sample_pdf("x")),
                           ("pic.jpg", PNG)):
            upload = SimpleUploadedFile(name, data)
            response = self.client.post(self.url, {"form": "upload", "doc-doc_type": "registration", "doc-file": upload})
            self.assertContains(response, "Upload a PDF, PNG or JPG file")
        self.assertFalse(Document.objects.exists())

    @override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=None)
    def test_upload_refuses_large_files(self):
        make_company(self.provider)
        self.client.force_login(self.provider)
        upload = SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024))
        response = self.client.post(self.url, {"form": "upload", "doc-doc_type": "registration", "doc-file": upload})
        self.assertContains(response, "larger than 5 MB")

    def test_submit_needs_the_registration_certificate(self):
        company = make_company(self.provider)
        self.client.force_login(self.provider)
        response = self.client.post(self.url, {"form": "submit"}, follow=True)
        self.assertContains(response, "Upload these documents before submitting")
        add_document(company)
        response = self.client.post(self.url, {"form": "submit"}, follow=True)
        self.assertContains(response, "Sent for verification")
        company.refresh_from_db()
        self.assertEqual(company.status, Company.Status.PENDING)
        self.assertIsNotNone(company.submitted_at)

    def test_a_rejected_document_does_not_count(self):
        company = make_company(self.provider)
        add_document(company, review=Document.Review.REJECTED)
        with self.assertRaises(services.VerificationError):
            services.submit(company, self.provider)

    def test_changing_identity_removes_the_badge(self):
        company = make_company(self.provider, status=Company.Status.VERIFIED, reg_no="C-12345", name="Test Works Ltd",
                               address="Plot 1, BSCIC", district="Gazipur", license_no="TL-9")
        self.client.force_login(self.provider)
        self.client.post(self.url, company_data(description="Only the description changed"))
        company.refresh_from_db()
        self.assertEqual(company.status, Company.Status.VERIFIED)
        response = self.client.post(self.url, company_data(address="New address 9"), follow=True)
        self.assertContains(response, "has to review your company again")
        company.refresh_from_db()
        self.assertEqual(company.status, Company.Status.UNVERIFIED)
        self.assertEqual(company.events.last().note, "Identity details were changed by the company")

    def test_documents_can_be_removed_only_before_review(self):
        company = make_company(self.provider)
        document = add_document(company)
        self.client.force_login(self.provider)
        company.status = Company.Status.PENDING
        company.save()
        self.client.post(self.url, {"form": "delete", "document": document.pk})
        self.assertTrue(Document.objects.filter(pk=document.pk).exists())
        company.status = Company.Status.INFO_REQUESTED
        company.save()
        path = document.file.path
        self.client.post(self.url, {"form": "delete", "document": document.pk})
        self.assertFalse(Document.objects.filter(pk=document.pk).exists())
        import os
        self.assertFalse(os.path.exists(path))

    def test_renter_saves_production_needs(self):
        company = make_company(self.renter)
        self.client.force_login(self.renter)
        self.client.post("/sme/profile/", {"form": "needs", "rq-product": "Jute bags", "rq-budget": "50000",
                                           "rq-start": "2027-01-15"})
        company.refresh_from_db()
        self.assertEqual(company.requirements, {"product": "Jute bags", "budget": 50000, "start": "2027-01-15"})

    def test_someone_elses_document_cannot_be_removed(self):
        other = make_company(self.renter)
        document = add_document(other)
        make_company(self.provider)
        self.client.force_login(self.provider)
        response = self.client.post(self.url, {"form": "delete", "document": document.pk})
        self.assertEqual(response.status_code, 404)


class DocumentAccessTests(CompanyTestCase):
    def setUp(self):
        super().setUp()
        self.document = add_document(make_company(self.provider))
        self.url = reverse("companies:document", args=[self.document.pk])

    def test_owner_and_admin_can_open_it_others_cannot(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.renter)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        for user in (self.provider, self.admin):
            self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertEqual(response["Content-Security-Policy"], "sandbox")
            self.assertIn("no-store", response["Cache-Control"])
            self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))

    def test_files_have_no_public_url(self):
        with self.assertRaises(ValueError):
            self.document.file.url


class ReviewTests(CompanyTestCase):
    def setUp(self):
        super().setUp()
        self.company = make_company(self.provider, status=Company.Status.PENDING)
        self.document = add_document(self.company)
        self.url = reverse("companies:detail", args=[self.company.pk])
        self.client.force_login(self.admin)

    def post(self, **data):
        return self.client.post(self.url, data, follow=True)

    def test_review_page_shows_the_application(self):
        response = self.client.get(self.url)
        self.assertContains(response, self.company.name)
        self.assertContains(response, "Verification checklist")
        self.assertContains(response, reverse("companies:document", args=[self.document.pk]))

    def test_other_roles_cannot_review(self):
        self.client.force_login(self.provider)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"action": "approve"}).status_code, 403)

    def test_approve_needs_every_check(self):
        response = self.post(action="approve", checks=["identity", "registration"])
        self.assertContains(response, "Confirm every item on the checklist")
        self.company.refresh_from_db()
        self.assertEqual(self.company.status, Company.Status.PENDING)

    def test_approve_verifies_accepts_documents_and_emails_the_company(self):
        response = self.post(action="approve", checks=self.company.checklist(), note="Looks right")
        self.assertContains(response, "approved")
        self.company.refresh_from_db()
        self.document.refresh_from_db()
        self.assertEqual(self.company.status, Company.Status.VERIFIED)
        self.assertEqual(self.document.review, Document.Review.ACCEPTED)
        self.assertEqual(list(self.company.events.values_list("status", flat=True)),
                         [Company.Status.UNDER_REVIEW, Company.Status.VERIFIED])
        self.assertEqual(self.company.events.last().actor, self.admin)
        self.assertEqual(mail.outbox[-1].to, [self.provider.email])
        self.assertIn("Approved", mail.outbox[-1].subject)

    def test_request_info_and_reject_need_a_note(self):
        for action in ("info", "reject"):
            response = self.post(action=action, note="  ")
            self.assertEqual(Company.objects.get(pk=self.company.pk).status, Company.Status.PENDING)
            self.assertNotEqual(response.status_code, 500)
        self.post(action="info", note="Clearer trade licence please")
        self.company.refresh_from_db()
        self.assertEqual(self.company.status, Company.Status.INFO_REQUESTED)
        self.assertEqual(self.company.review_note, "Clearer trade licence please")
        self.assertIn("Clearer trade licence please", mail.outbox[-1].body)

    def test_cannot_approve_while_waiting_for_the_company(self):
        self.company.status = Company.Status.INFO_REQUESTED
        self.company.save()
        response = self.post(action="approve", checks=self.company.checklist())
        self.assertContains(response, "Waiting for the company")

    def test_documents_are_decided_only_during_review(self):
        response = self.post(action="doc_reject", document=self.document.pk, note="Blurry")
        self.assertContains(response, "Start the review")
        self.post(action="review")
        self.post(action="doc_reject", document=self.document.pk, note="")
        self.document.refresh_from_db()
        self.assertEqual(self.document.review, Document.Review.PENDING)
        self.post(action="doc_reject", document=self.document.pk, note="Blurry")
        self.document.refresh_from_db()
        self.assertEqual((self.document.review, self.document.note), (Document.Review.REJECTED, "Blurry"))
        response = self.post(action="approve", checks=self.company.checklist())
        self.assertContains(response, "missing or were rejected")

    def test_revoking_an_approval(self):
        self.company.status = Company.Status.VERIFIED
        self.company.save()
        response = self.post(action="reject", note="Licence expired")
        self.assertContains(response, "Approval revoked")
        self.company.refresh_from_db()
        self.assertEqual(self.company.status, Company.Status.REJECTED)

    def test_a_company_can_submit_again_after_rejection(self):
        self.post(action="reject", note="Wrong certificate")
        services.submit(self.company, self.provider)
        self.assertEqual(Company.objects.get(pk=self.company.pk).status, Company.Status.PENDING)


class AdminListTests(CompanyTestCase):
    def setUp(self):
        super().setUp()
        self.pending = make_company(self.provider, status=Company.Status.PENDING, name="Alpha Plastics")
        self.verified = make_company(self.renter, status=Company.Status.VERIFIED, name="Beta Foods")
        self.client.force_login(self.admin)

    def data(self, url, **params):
        params = {"draw": "3", "start": "0", "length": "25", "order[0][column]": "0", "order[0][dir]": "asc",
                  "columns[0][data]": "company", **params}
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_queues_and_lists_load(self):
        for section in ("providers", "renters", "companies", "users", "overview"):
            response = self.client.get(f"/admin/{section}/")
            self.assertEqual(response.status_code, 200, section)
        response = self.client.get("/admin/providers/")
        self.assertContains(response, 'class="count"')  # one provider waiting
        self.assertContains(response, "dataTables.min.js")

    def test_company_data_filters_and_searches(self):
        url = reverse("companies:data")
        body = self.data(url)
        self.assertEqual((body["draw"], body["recordsTotal"], body["recordsFiltered"]), (3, 2, 2))
        self.assertIn("Alpha Plastics", body["data"][0]["company"])
        self.assertEqual(self.data(url, role="renter")["recordsTotal"], 1)
        self.assertEqual(self.data(url, role="provider", bucket="pending")["recordsTotal"], 1)
        self.assertEqual(self.data(url, status="verified")["recordsTotal"], 1)
        body = self.data(url, **{"search[value]": "beta"})
        self.assertEqual((body["recordsTotal"], body["recordsFiltered"]), (2, 1))

    def test_company_data_escapes_names(self):
        Company.objects.filter(pk=self.pending.pk).update(name="<script>x</script>")
        body = self.data(reverse("companies:data"))
        self.assertNotIn("<script>", str(body["data"]))

    def test_lists_are_for_administrators_only(self):
        self.client.force_login(self.provider)
        for url in (reverse("companies:data"), reverse("companies:users_data"), "/admin/companies/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_suspend_and_restore_a_user(self):
        url = reverse("companies:user_active", args=[self.renter.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.renter.refresh_from_db()
        self.assertFalse(self.renter.is_active)
        self.client.logout()
        self.assertFalse(self.client.login(email=self.renter.email, password=PASSWORD))
        self.client.force_login(self.admin)
        self.client.post(url)
        self.renter.refresh_from_db()
        self.assertTrue(self.renter.is_active)

    def test_administrators_cannot_be_suspended(self):
        other = make_user(User.Role.ADMIN, email="second-admin@example.com")
        self.client.post(reverse("companies:user_active", args=[other.pk]))
        other.refresh_from_db()
        self.assertTrue(other.is_active)

    def test_users_data(self):
        body = self.data(reverse("companies:users_data"), **{"columns[0][data]": "name"})
        self.assertEqual(body["recordsTotal"], 3)
        body = self.data(reverse("companies:users_data"), role="renter", **{"columns[0][data]": "name"})
        self.assertEqual(body["recordsTotal"], 1)
        self.assertIn("Beta Foods", body["data"][0]["company"])
        self.assertIn("csrfmiddlewaretoken", body["data"][0]["action"])


    def test_queue_rows_carry_the_prototype_actions(self):
        row = self.data(reverse("companies:data"), role="provider", bucket="pending")["data"][0]
        for word in ("View Details", 'data-dialog="approve"', 'data-dialog="info"', 'data-dialog="reject"'):
            self.assertIn(word, row["actions"])
        row = self.data(reverse("companies:data"), role="renter", bucket="approved")["data"][0]
        self.assertIn("Revoke", row["actions"])
        self.assertNotIn('data-dialog="approve"', row["actions"])
        page = self.client.get("/admin/providers/")
        self.assertContains(page, 'id="dlg-approve"')
        self.assertContains(page, 'id="check-labels"')

    def test_a_decision_from_the_queue_returns_to_it(self):
        url = reverse("companies:detail", args=[self.pending.pk])
        response = self.client.post(url, {"action": "info", "note": "Send the trade licence",
                                          "next": "/admin/providers/?tab=pending"})
        self.assertRedirects(response, "/admin/providers/?tab=pending", fetch_redirect_response=False)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Company.Status.INFO_REQUESTED)

    def test_next_must_stay_inside_the_admin_workspace(self):
        url = reverse("companies:detail", args=[self.pending.pk])
        for bad in ("https://evil.example/admin/", "//evil.example/admin/", "/owner/overview/"):
            response = self.client.post(url, {"action": "review", "next": bad})
            self.assertRedirects(response, url, fetch_redirect_response=False)

    def test_all_companies_filters_like_the_prototype(self):
        page = self.client.get("/admin/companies/")
        self.assertContains(page, "Alpha Plastics")       # waiting for a decision (default)
        self.assertNotContains(page, "Beta Foods")
        page = self.client.get("/admin/companies/?f=verified")
        self.assertContains(page, "Beta Foods")
        self.assertNotContains(page, "Alpha Plastics")
        self.assertContains(self.client.get("/admin/companies/?f=all"), "Alpha Plastics")
        self.assertContains(self.client.get("/admin/companies/?f=rejected"), "No companies in this list")
        self.assertContains(self.client.get("/admin/companies/?f=nonsense"), "Alpha Plastics")

    def test_start_review_from_all_companies(self):
        url = reverse("companies:detail", args=[self.pending.pk])
        back = "/admin/companies/?f=queue&page=1#company-%d" % self.pending.pk
        response = self.client.post(url, {"action": "review", "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Company.Status.UNDER_REVIEW)
        self.assertContains(self.client.get("/admin/companies/"), "Approve and verify")


class OverviewTests(CompanyTestCase):
    def test_provider_overview_shows_the_verification_banner(self):
        self.client.force_login(self.provider)
        response = self.client.get("/owner/overview/")
        self.assertContains(response, "Your company is not verified")
        make_company(self.provider, status=Company.Status.VERIFIED)
        response = self.client.get("/owner/overview/")
        self.assertNotContains(response, "Your company is not verified")

    def test_admin_overview_counts_applications(self):
        make_company(self.provider, status=Company.Status.PENDING)
        Event.objects.create(company=self.provider.company, status=Company.Status.PENDING, note="Submitted for verification")
        self.client.force_login(self.admin)
        response = self.client.get("/admin/overview/")
        self.assertContains(response, "Pending Provider Applications")
        self.assertContains(response, "Recent verification activity")
        self.assertContains(response, self.provider.company.name)


@override_settings(PRIVATE_MEDIA_ROOT=TEMP, MEDIA_ROOT=TEMP)
class SeedTests(TestCase):
    def test_seed_demo_creates_companies_with_sample_documents(self):
        from django.core.management import call_command
        from io import StringIO

        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())  # running twice is safe
        self.assertEqual(Company.objects.count(), 10)
        self.assertEqual(Company.objects.filter(status=Company.Status.PENDING).count(), 2)
        bengal = Company.objects.get(user__email="bengal@makron.demo")
        self.assertTrue(bengal.is_verified)
        self.assertEqual(bengal.documents.count(), 2)
        self.assertTrue(bengal.documents.first().file.open("rb").read(5) == b"%PDF-")
