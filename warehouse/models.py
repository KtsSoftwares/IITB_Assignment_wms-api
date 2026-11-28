from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        AUDITOR = "AUDITOR", "Auditor"
        TECHNICIAN = "TECHNICIAN", "Technician"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TECHNICIAN)


class Pallet(models.Model):
    pallet_number = models.CharField(max_length=64, unique=True)
    barcode = models.CharField(max_length=128)
    item_name = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField()
    loaded_at = models.DateTimeField(auto_now_add=True)
    loaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.pallet_number} ({self.item_name})"


class StorageLocation(models.Model):
    code = models.CharField(max_length=4, primary_key=True)  # e.g., A1..E5
    col = models.CharField(max_length=1)  # A..E
    row = models.PositiveSmallIntegerField()  # 1..5
    is_transfer_point = models.BooleanField(default=False)
    pallet = models.OneToOneField(
        Pallet, on_delete=models.SET_NULL, null=True, blank=True, related_name="location"
    )

    class Meta:
        ordering = ["row", "col"]

    @property
    def is_occupied(self) -> bool:
        return self.pallet is not None

    def __str__(self):
        return self.code


class Shuttle(models.Model):
    identifier = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=32, default="IDLE")
    battery_percentage = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.identifier} ({self.status} - {self.battery_percentage}%)"


class DailyOccupancySnapshot(models.Model):
    date = models.DateField(unique=True)
    occupied_count = models.PositiveSmallIntegerField()
    free_count = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"{self.date}: {self.occupied_count}/24 occupied"