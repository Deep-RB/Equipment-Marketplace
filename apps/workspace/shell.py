"""Shared pieces for every page drawn inside a workspace (side menu, role check)."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.translation import gettext as _

from .menus import WORKSPACES


def ui_text():
    """Words used by the table and dropdown scripts, in the page's language."""
    return {
        "noResults": _("No results found"),
        "searching": _("Searching…"),
        "confirm": _("Are you sure?"),
        "dt": {
            "search": "",
            "searchPlaceholder": _("Search"),
            "lengthMenu": _("_MENU_ per page"),
            "info": _("_START_–_END_ of _TOTAL_"),
            "infoEmpty": _("Nothing to show"),
            "infoFiltered": _("(filtered from _MAX_)"),
            "zeroRecords": _("Nothing found"),
            "emptyTable": _("Nothing here yet"),
            "processing": _("Loading…"),
            "paginate": {"first": "«", "previous": "‹", "next": "›", "last": "»"},
            "aria": {"paginate": {"first": _("First page"), "previous": _("Previous page"),
                                  "next": _("Next page"), "last": _("Last page")}},
        },
    }


def menu_counts(user):
    """Numbers shown beside side-menu items (work waiting for this person)."""
    if not user.is_platform_admin:
        return {}
    from apps.companies.models import Company  # the workspace app does not depend on these at import time
    from apps.machines.models import Machine

    waiting = (Company.Status.PENDING, Company.Status.UNDER_REVIEW)
    rows = Company.objects.filter(status__in=waiting).values_list("user__role", flat=True)
    roles = list(rows)
    machines = Machine.objects.filter(status=Machine.Status.PENDING, is_removed=False).count()
    return {"providers": roles.count("provider"), "renters": roles.count("renter"), "machines": machines}


def context_for(request, space, section):
    """Menu context for a workspace page, or None if the user has another role."""
    workspace = WORKSPACES[space]
    if request.user.role != workspace.role:
        return None
    return {"workspace": workspace, "item": workspace.find(section), "space": space,
            "menu_counts": menu_counts(request.user), "ui_text": ui_text()}


def wrong_role(request):
    return render(request, "workspace/wrong_role.html", status=403)


def workspace_view(space, section):
    """Decorator for a view drawn inside a workspace: signs in, checks the role
    and passes the menu context as the second argument."""
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            ctx = context_for(request, space, section)
            if ctx is None:
                return wrong_role(request)
            return view(request, ctx, *args, **kwargs)
        return wrapper
    return decorator
