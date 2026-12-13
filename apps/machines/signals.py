from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import MachinePhoto


@receiver(post_delete, sender=MachinePhoto)
def remove_photo_file(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)
