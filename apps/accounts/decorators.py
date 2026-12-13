from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render


def role_required(*roles):
    """Allow only signed-in users with one of these roles. Others get a page pointing to their own workspace."""
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if roles and user.role not in roles:
                return render(request, "workspace/wrong_role.html", status=403)
            return view(request, *args, **kwargs)
        return wrapped
    return decorator
