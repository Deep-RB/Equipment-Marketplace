"""The company's own side: profile, documents, sending for verification, and
the protected file download used by both the company and administrators."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from . import services
from .forms import CompanyForm, DocumentForm, RequirementsForm
from .models import Company, Document


def company_of(user):
    return Company.objects.filter(user=user).first()


def profile_section(request, ctx):
    """/owner/company-profile/ and /sme/profile/."""
    user = request.user
    company = company_of(user)
    action = request.POST.get("form") if request.method == "POST" else None
    initial = None if company else {"contact": user.name, "phone": user.phone, "email": user.email}
    form = CompanyForm(instance=company, initial=initial, prefix="co")
    needs = RequirementsForm(initial=company.requirements if company else None, prefix="rq") if user.is_renter else None
    upload = DocumentForm(prefix="doc")

    if action == "details":
        before = {f: getattr(company, f) for f in Company.IDENTITY_FIELDS} if company else {}
        # A fresh copy, so a failed save does not show half-changed values elsewhere on the page.
        instance = Company.objects.get(pk=company.pk) if company else None
        form = CompanyForm(request.POST, request.FILES, instance=instance, prefix="co")
        if form.is_valid():
            saved = form.save(commit=False)
            if company is None:
                saved.user = user
                saved.save()
                services.created(saved, user)
                messages.success(request, _("Company details saved. Next, upload your documents and send them for verification."))
            else:
                saved.save()
                if services.identity_changed(saved, before, user):
                    messages.warning(request, _("You changed identity details, so an administrator has to review your company again."))
                else:
                    messages.success(request, _("Company details saved."))
            return redirect(request.path)
        messages.error(request, _("Please correct the highlighted fields."))
    elif action and company is None:
        messages.error(request, _("Save your company details first."))
        return redirect(request.path)
    elif action == "needs" and user.is_renter:
        needs = RequirementsForm(request.POST, prefix="rq")
        if needs.is_valid():
            company.requirements = needs.as_json()
            company.save(update_fields=["requirements", "updated_at"])
            messages.success(request, _("Production needs saved."))
            return redirect(request.path)
    elif action == "upload":
        upload = DocumentForm(request.POST, request.FILES, prefix="doc")
        if upload.is_valid():
            f = upload.cleaned_data["file"]
            Document.objects.create(company=company, doc_type=upload.cleaned_data["doc_type"], file=f,
                                    original_name=f.name[-200:], content_type=upload.content_type, size=f.size)
            messages.success(request, _("File uploaded."))
            return redirect(request.path + "#documents")
    elif action == "delete":
        document = get_object_or_404(Document, pk=request.POST.get("document") or 0, company=company)
        if document.can_delete:
            document.delete()
            messages.success(request, _("File removed."))
        else:
            messages.error(request, _("This file is part of your application and cannot be removed now."))
        return redirect(request.path + "#documents")
    elif action == "submit":
        try:
            services.submit(company, user)
            messages.success(request, _("Sent for verification. An administrator will review your company."))
        except services.VerificationError as e:
            messages.error(request, str(e))
        return redirect(request.path)
    elif action:
        return HttpResponseBadRequest()

    if company:
        documents = list(company.documents.all())
        required = company.required_doc_types()
        missing = company.missing_doc_types()
        labels = dict(Document.Type.choices)
        ctx.update(
            documents=documents,
            required_docs=[(t, labels[t], t not in missing) for t in required],
            events=company.events.select_related("actor"),
        )
    ctx.update(company=company, form=form, needs=needs, upload=upload, uses_select2=True)
    return render(request, "companies/profile.html", ctx)


@login_required
@require_GET
def document_file(request, pk):
    """Send a verification document to its company or to an administrator.
    Shown in the browser (PDF and images only, checked at upload) inside a
    sandbox, never cached; ?download=1 saves it instead."""
    document = get_object_or_404(Document.objects.select_related("company"), pk=pk)
    if not (request.user.is_platform_admin or document.company.user_id == request.user.pk):
        raise Http404
    try:
        handle = document.file.open("rb")
    except FileNotFoundError:
        raise Http404 from None
    response = FileResponse(handle, content_type=document.content_type,
                            as_attachment=request.GET.get("download") == "1", filename=document.original_name)
    response["Content-Security-Policy"] = "sandbox"
    response["Cache-Control"] = "private, no-store"
    return response
