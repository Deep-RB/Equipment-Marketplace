from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

from .models import Company, Document


@receiver(post_delete, sender=Document)
def remove_document_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)


@receiver(post_delete, sender=Company)
def remove_logo(sender, instance, **kwargs):
    if instance.logo:
        instance.logo.delete(save=False)


@receiver(pre_save, sender=Company)
def remove_replaced_logo(sender, instance, **kwargs):
    if not instance.pk:
        return
    old = Company.objects.filter(pk=instance.pk).values_list("logo", flat=True).first()
    if old and old != instance.logo.name:
        instance.logo.storage.delete(old)
