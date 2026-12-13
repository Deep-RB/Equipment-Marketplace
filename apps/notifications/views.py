"""The Notifications page (the prototype's dash.tsx: Notifications)."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import Notification

LIMIT = 100


def notifications_section(request, ctx):
    """/owner/notifications/, /sme/notifications/ and /admin/notifications/."""
    if request.method == "POST":
        request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return redirect(request.path)
    ctx.update(items=list(request.user.notifications.all()[:LIMIT]))
    return render(request, "notifications/list.html", ctx)


@login_required
@require_POST
def open_notification(request, pk):
    """Mark one notification read and go to what it is about."""
    item = get_object_or_404(Notification, pk=pk, user=request.user)
    if item.read_at is None:
        item.read_at = timezone.now()
        item.save(update_fields=["read_at"])
    safe = item.link and url_has_allowed_host_and_scheme(item.link, allowed_hosts={request.get_host()},
                                                          require_https=request.is_secure())
    return redirect(item.link if safe else reverse(f"workspace:{request.user.space}", args=["notifications"]))
