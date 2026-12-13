from django.contrib import admin

from .models import Company, Document, Event


class DocumentInline(admin.TabularInline):
    model = Document
    extra = 0
    fields = ("doc_type", "original_name", "content_type", "size", "review", "note", "uploaded_at")
    readonly_fields = ("original_name", "content_type", "size", "uploaded_at")


class EventInline(admin.TabularInline):
    model = Event
    extra = 0
    fields = ("at", "status", "actor", "note", "checks")
    readonly_fields = fields
    can_delete = False


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "industry", "district", "status", "submitted_at")
    list_filter = ("status", "industry", "user__role")
    search_fields = ("name", "reg_no", "email", "user__email")
    raw_id_fields = ("user",)
    inlines = [DocumentInline, EventInline]


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("company", "status", "actor", "at")
    list_filter = ("status",)
    search_fields = ("company__name",)
    readonly_fields = ("company", "status", "actor", "note", "checks", "at")
