def unread(request):
    """Unread notifications, counted next to the Dashboard link (the prototype's me.unread)."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {"unread_count": user.notifications.filter(read_at__isnull=True).count()}
