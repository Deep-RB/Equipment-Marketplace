from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from .models import ContactCode, User


class UserCreateForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ["email", "name", "role"]


class UserEditForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = UserCreateForm
    form = UserEditForm
    ordering = ["-date_joined"]
    list_display = ["email", "name", "role", "phone", "email_verified_at", "is_active", "is_demo", "date_joined"]
    list_filter = ["role", "is_active", "is_demo", "is_staff"]
    search_fields = ["email", "name", "phone"]
    readonly_fields = ["last_login", "date_joined"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Person", {"fields": ["name", "phone", "role", "is_demo"]}),
        ("Verification", {"fields": ["email_verified_at", "phone_verified_at"]}),
        ("Access", {"fields": ["is_active", "is_staff", "is_superuser", "groups", "user_permissions"]}),
        ("Dates", {"fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [
        (None, {"classes": ["wide"], "fields": ["email", "name", "role", "usable_password", "password1", "password2"]}),
    ]


@admin.register(ContactCode)
class ContactCodeAdmin(admin.ModelAdmin):
    list_display = ["user", "channel", "target", "created_at", "expires_at", "attempts", "used_at"]
    list_filter = ["channel"]
    search_fields = ["user__email", "target"]
    readonly_fields = [f.name for f in ContactCode._meta.fields]

    def has_add_permission(self, request):
        return False
