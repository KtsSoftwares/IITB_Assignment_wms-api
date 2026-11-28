import os
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from warehouse.models import User, Pallet, StorageLocation, Shuttle, DailyOccupancySnapshot


class Command(BaseCommand):
    help = "Idempotently seed warehouse grid, shuttle, demo users, and 7-day sample history."

    @transaction.atomic
    def handle(self, *args, **options):
        # 1. Seed 5x5 Warehouse Grid (A1..E5)
        cols = ["A", "B", "C", "D", "E"]
        for row in range(1, 6):
            for col in cols:
                code = f"{col}{row}"
                StorageLocation.objects.get_or_create(
                    code=code,
                    defaults={
                        "col": col,
                        "row": row,
                        "is_transfer_point": (code == "A1"),
                    },
                )

        # 2. Seed Shuttle
        Shuttle.objects.get_or_create(
            identifier="SH-01",
            defaults={"status": "IDLE", "battery_percentage": 92},
        )

        # 3. Seed Demo Accounts from EVAL_* env vars
        demo_specs = [
            (
                os.environ.get("EVAL_ADMIN_USERNAME", "demo_admin"),
                os.environ.get("EVAL_ADMIN_PASSWORD"),
                User.Role.ADMIN,
                True,
            ),
            (
                os.environ.get("EVAL_AUDITOR_USERNAME", "demo_auditor"),
                os.environ.get("EVAL_AUDITOR_PASSWORD"),
                User.Role.AUDITOR,
                False,
            ),
            (
                os.environ.get("EVAL_TECHNICIAN_USERNAME", "demo_technician"),
                os.environ.get("EVAL_TECHNICIAN_PASSWORD"),
                User.Role.TECHNICIAN,
                False,
            ),
        ]

        tech_user = None
        for username, password, role, is_staff in demo_specs:
            if not username:
                continue
            user, _ = User.objects.update_or_create(
                username=username,
                defaults={
                    "role": role,
                    "is_staff": is_staff,
                    "is_superuser": is_staff,
                    "is_active": True,
                },
            )
            if password:
                user.set_password(password)
                user.save(update_fields=["password"])
            if role == User.Role.TECHNICIAN:
                tech_user = user

        # 4. Seed Initial Pallets only if the warehouse is completely empty and has no history
        if not Pallet.objects.exists() and not DailyOccupancySnapshot.objects.exists():
            sample_pallets = [
                ("B1", "PLT-1001", "890123450001", "Industrial Servo Motors", 24),
                ("C2", "PLT-1002", "890123450002", "Copper Wiring Spools", 40),
                ("D3", "PLT-1003", "890123450003", "Optical Sensors Pack", 120),
                ("E2", "PLT-1004", "890123450004", "Aluminum Extrusion Bars", 15),
                ("B4", "PLT-1005", "890123450005", "Hydraulic Valve Kits", 30),
                ("D5", "PLT-1006", "890123450006", "Lithium Battery Modules", 18),
            ]
            for loc_code, p_num, barcode, item, qty in sample_pallets:
                loc = StorageLocation.objects.get(code=loc_code)
                pallet = Pallet.objects.create(
                    pallet_number=p_num,
                    barcode=barcode,
                    item_name=item,
                    quantity=qty,
                    loaded_by=tech_user,
                )
                loc.pallet = pallet
                loc.save(update_fields=["pallet"])

        # 5. Seed 7-Day Historical Occupancy if missing
        today = date.today()
        current_occupied = StorageLocation.objects.filter(
            is_transfer_point=False, pallet__isnull=False
        ).count()

        prior_counts = [4, 5, 7, 6, 8, 5]  # Days -6 through -1
        for offset, occ in zip(range(6, 0, -1), prior_counts):
            snap_date = today - timedelta(days=offset)
            DailyOccupancySnapshot.objects.get_or_create(
                date=snap_date,
                defaults={"occupied_count": occ, "free_count": 24 - occ},
            )

        DailyOccupancySnapshot.objects.update_or_create(
            date=today,
            defaults={
                "occupied_count": current_occupied,
                "free_count": 24 - current_occupied,
            },
        )

        self.stdout.write(self.style.SUCCESS("Warehouse demo data seeded successfully."))