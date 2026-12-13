from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render

from apps.accounts.models import User
from apps.accounts.sms import sms_enabled
from apps.accounts.views import settings_section

from .menus import WORKSPACES


@login_required
def home(request):
    """/dashboard/ sends each person to their own workspace."""
    return redirect(request.user.home_url)


@login_required
def space_root(request, space):
    return redirect("workspace:" + space, "overview")


@login_required
def section(request, space, section):
    workspace = WORKSPACES[space]
    if request.user.role != workspace.role:
        return render(request, "workspace/wrong_role.html", status=403)
    item = workspace.find(section)
    if item is None:
        raise Http404
    context = {"workspace": workspace, "item": item, "space": space}

    if section == "overview":
        context.update(_overview(request.user))
        return render(request, "workspace/overview.html", context)
    if section == "settings":
        result = settings_section(request, space)
        if isinstance(result, HttpResponse):
            return result
        context.update(result)
        return render(request, "workspace/settings.html", context)
    return render(request, "workspace/coming.html", context)


def _overview(user):
    data = {"sms_enabled": sms_enabled()}
    if user.is_platform_admin:
        data["counts"] = User.objects.aggregate(
            providers=Count("id", filter=Q(role=User.Role.PROVIDER)),
            renters=Count("id", filter=Q(role=User.Role.RENTER)),
            admins=Count("id", filter=Q(role=User.Role.ADMIN)),
            unverified=Count("id", filter=Q(email_verified_at__isnull=True)),
            suspended=Count("id", filter=Q(is_active=False)),
        )
        data["recent_users"] = User.objects.exclude(role=User.Role.ADMIN).order_by("-date_joined")[:8]
    return data
