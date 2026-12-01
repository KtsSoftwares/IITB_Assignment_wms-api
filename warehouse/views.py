from datetime import date
from typing import Any, cast
from django.db import transaction
from django.http import JsonResponse
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User, Pallet, StorageLocation, Shuttle, DailyOccupancySnapshot
from .permissions import IsAdmin, IsTechnicianOrAdmin, IsAuditorOrAdmin
from .serializers import (
    UserSerializer,
    StorageLocationSerializer,
    LoadPalletInputSerializer,
    UnloadPalletInputSerializer,
    ShuttleSerializer,
    DailyOccupancySnapshotSerializer,
)


def sync_today_snapshot():
    occupied = StorageLocation.objects.filter(is_transfer_point=False, pallet__isnull=False).count()
    free = 24 - occupied
    DailyOccupancySnapshot.objects.update_or_create(
        date=date.today(),
        defaults={"occupied_count": occupied, "free_count": free},
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    return JsonResponse({"status": "ok"})


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        data: dict[str, Any] = super().validate(attrs)
        user = cast(User, self.user)
        data["user"] = {
            "id": user.pk,
            "username": user.username,
            "role": user.role,
        }
        return data


class LoginView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    return Response({
        "id": request.user.id,
        "username": request.user.username,
        "role": request.user.role,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def warehouse_map_view(request):
    locations = StorageLocation.objects.select_related("pallet", "pallet__loaded_by").all()
    occupied_count = sum(1 for loc in locations if not loc.is_transfer_point and loc.is_occupied)
    return Response({
        "occupied_count": occupied_count,
        "free_count": 24 - occupied_count,
        "locations": StorageLocationSerializer(locations, many=True).data,
    })


@api_view(["POST"])
@permission_classes([IsTechnicianOrAdmin])
def load_pallet_view(request):
    serializer = LoadPalletInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data: dict[str, Any] = cast(dict[str, Any], serializer.validated_data)
    code = data["location_code"].strip().upper()

    with transaction.atomic():
        try:
            location = StorageLocation.objects.select_for_update().get(code=code)
        except StorageLocation.DoesNotExist:
            return Response({"detail": f"Location '{code}' does not exist."}, status=status.HTTP_400_BAD_REQUEST)

        if location.is_transfer_point:
            return Response({"detail": "Cannot store a pallet at transfer point A1."}, status=status.HTTP_400_BAD_REQUEST)

        if location.is_occupied:
            return Response({"detail": f"Location '{code}' is already occupied."}, status=status.HTTP_409_CONFLICT)

        if Pallet.objects.filter(pallet_number=data["pallet_number"].strip()).exists():
            return Response({"detail": "Pallet number already exists in warehouse."}, status=status.HTTP_400_BAD_REQUEST)

        pallet = Pallet.objects.create(
            pallet_number=data["pallet_number"].strip(),
            barcode=data["barcode"].strip(),
            item_name=data["item_name"].strip(),
            quantity=data["quantity"],
            loaded_by=request.user,
        )
        location.pallet = pallet
        location.save(update_fields=["pallet"])
        sync_today_snapshot()

    return Response(
        {
            "message": f"Pallet {pallet.pallet_number} transferred via A1 to {location.code}.",
            "location": StorageLocationSerializer(location).data,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsTechnicianOrAdmin])
def unload_pallet_view(request):
    serializer = UnloadPalletInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data: dict[str, Any] = cast(dict[str, Any], serializer.validated_data)
    code = data["location_code"].strip().upper()

    with transaction.atomic():
        try:
            location = StorageLocation.objects.select_for_update().get(code=code)
        except StorageLocation.DoesNotExist:
            return Response({"detail": f"Location '{code}' does not exist."}, status=status.HTTP_400_BAD_REQUEST)

        if location.is_transfer_point:
            return Response({"detail": "Transfer point A1 cannot be unloaded."}, status=status.HTTP_400_BAD_REQUEST)

        if not location.is_occupied:
            return Response({"detail": f"Location '{code}' is already empty."}, status=status.HTTP_400_BAD_REQUEST)

        pallet = cast(Pallet, location.pallet)
        pallet_number = pallet.pallet_number
        location.pallet = None
        location.save(update_fields=["pallet"])
        pallet.delete()
        sync_today_snapshot()

    return Response({
        "message": f"Pallet {pallet_number} returned to A1 and removed from stock.",
        "location": StorageLocationSerializer(location).data,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def shuttle_status_view(request):
    shuttle = Shuttle.objects.first()
    if not shuttle:
        return Response({"detail": "No shuttle configured."}, status=status.HTTP_404_NOT_FOUND)
    return Response(ShuttleSerializer(shuttle).data)


@api_view(["GET"])
@permission_classes([IsAuditorOrAdmin])
def auditor_dashboard_view(request):
    locations = StorageLocation.objects.select_related("pallet", "pallet__loaded_by").filter(is_transfer_point=False)
    occupied_locations = [loc for loc in locations if loc.is_occupied]
    occupied_count = len(occupied_locations)
    free_count = 24 - occupied_count

    history = DailyOccupancySnapshot.objects.order_by("-date")[:7]
    history_ordered = list(reversed(history))

    return Response({
        "summary": {
            "total_storage": 24,
            "occupied_count": occupied_count,
            "free_count": free_count,
            "utilization_percent": round((occupied_count / 24) * 100, 1),
        },
        "history": DailyOccupancySnapshotSerializer(history_ordered, many=True).data,
        "occupied_locations": StorageLocationSerializer(occupied_locations, many=True).data,
    })


class UserAdminViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.id == getattr(request.user, "id", None):
            return Response({"detail": "You cannot delete your own admin account."}, status=status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)