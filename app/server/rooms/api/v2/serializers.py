# -*- coding: utf-8 -*-
from rest_framework import serializers

from server.rooms.api.serializers import BaseRoomSerializer
from server.rooms.models import RoomLock, UserRoom
from server.users.api.serializers import UserDataSerializer
from server.users.models import User
from server.utils.time_manager import parse_timezone


class UserRoomSerializer(serializers.ModelSerializer):
    room_name = serializers.CharField(source="room.name")
    user = UserDataSerializer()

    class Meta:
        ref_name = "UserRoomSerializer_v2"
        model = UserRoom
        fields = ("room_name", "user")


class RoomMemberSerializer(serializers.ModelSerializer):
    user = UserDataSerializer()

    class Meta:
        ref_name = "RoomMemberSerializer_v2"
        model = UserRoom
        fields = ("user", "joined_at")


class RoomLockSerializer(serializers.ModelSerializer):
    user = UserDataSerializer()
    password = serializers.SerializerMethodField("send_password")

    class Meta:
        ref_name = "RoomLockSerializer_v2"
        model = RoomLock
        fields = ("user", "password", "expiration_date")

    def send_password(self, obj):
        request = self.context.get("request")

        return obj.password if request and obj.user == request.user else None


class RoomLockWithPasswordSerializer(serializers.ModelSerializer):
    user = UserDataSerializer()

    class Meta:
        ref_name = "RoomLockWithPasswordSerializer_v2"
        model = RoomLock
        fields = ("user", "password", "expiration_date")


class RoomSerializer(BaseRoomSerializer):
    lock = RoomLockSerializer(read_only=True)
    members = RoomMemberSerializer(source="userroom_set", read_only=True, many=True)

    class Meta(BaseRoomSerializer.Meta):
        ref_name = "RoomSerializer_v2"


class RoomWithLockPasswordSerializer(RoomSerializer):
    lock = RoomLockWithPasswordSerializer(read_only=True)

    class Meta(RoomSerializer.Meta):
        ref_name = "RoomWithLockPasswordSerializer_v2"


class RoomMemberCreateMethodSerializer(serializers.BaseSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects)
    password = serializers.CharField(max_length=4, required=False)

    class Meta:
        ref_name = "RoomMemberCreateMethodSerializer_v2"

    def __init__(self, *args, **kwargs):
        super(RoomMemberCreateMethodSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        representation = {"user": instance.user}

        if instance.password is not None:
            representation["password"] = instance.password

        return representation

    def to_internal_value(self, data):
        user = data.get("user")
        password = data.get("password")

        if user is None:
            raise serializers.ValidationError({"user": "This field is required."}, code="required")

        return {"user": user, "password": password}


class RoomMemberDestroyMethodSerializer(serializers.BaseSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects)

    class Meta:
        ref_name = "RoomMemberDestroyMethodSerializer_v2"

    def __init__(self, *args, **kwargs):
        super(RoomMemberDestroyMethodSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        return {"user": instance.user}

    def to_internal_value(self, data):
        user = data.get("user")

        if user is None:
            raise serializers.ValidationError({"user": "This field is required."}, code="required")

        return {"user": user}


class RoomLockCreateMethodSerializer(serializers.BaseSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects)

    class Meta:
        ref_name = "RoomLockCreateMethodSerializer_v2"

    def __init__(self, *args, **kwargs):
        super(RoomLockCreateMethodSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        return {"user": instance.user}

    def to_internal_value(self, data):
        user = data.get("user")

        if user is None:
            raise serializers.ValidationError({"user": "This field is required."}, code="required")

        return {"user": user}


class RoomLockCreateMethodAdminSerializer(serializers.BaseSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects)
    expiration_date = serializers.DateTimeField(input_formats=["iso-8601"], required=False)

    class Meta:
         ref_name = "RoomLockCreateMethodAdminSerializer_v2"

    def __init__(self, *args, **kwargs):
        super(RoomLockCreateMethodAdminSerializer, self).__init__(*args, **kwargs)

    def to_representation(self, instance):
        representation = {"user": instance.user}

        if instance.expiration_date is not None:
            representation["expiration_date"] = instance.expiration_date

        return representation

    def to_internal_value(self, data):
        user = data.get("user")
        expiration_date = data.get("expiration_date")

        if user is None:
            raise serializers.ValidationError({"user": "This field is required."}, code="required")

        return {"user": user} if expiration_date is None else \
            {"user": user, "expiration_date": parse_timezone(expiration_date)}
