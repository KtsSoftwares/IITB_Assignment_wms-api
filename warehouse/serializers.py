from rest_framework import serializers
from .models import User, Pallet, StorageLocation, Shuttle, DailyOccupancySnapshot


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "password"]

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "Password is required when creating a user."})
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class PalletSerializer(serializers.ModelSerializer):
    loaded_by_username = serializers.CharField(source="loaded_by.username", read_only=True)

    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "item_name", "quantity", "loaded_at", "loaded_by_username"]


class StorageLocationSerializer(serializers.ModelSerializer):
    is_occupied = serializers.BooleanField(read_only=True)
    pallet = PalletSerializer(read_only=True)

    class Meta:
        model = StorageLocation
        fields = ["code", "col", "row", "is_transfer_point", "is_occupied", "pallet"]


class LoadPalletInputSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(max_length=64)
    barcode = models.CharField(max_length=128) if False else serializers.CharField(max_length=128)
    item_name = serializers.CharField(max_length=255)
    quantity = serializers.IntegerField(min_value=1)
    location_code = serializers.CharField(max_length=4)


class UnloadPalletInputSerializer(serializers.Serializer):
    location_code = serializers.CharField(max_length=4)


class ShuttleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shuttle
        fields = ["identifier", "status", "battery_percentage", "updated_at"]


class DailyOccupancySnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyOccupancySnapshot
        fields = ["date", "occupied_count", "free_count"]