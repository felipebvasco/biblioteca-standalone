from datetime import timedelta

from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import serializers

from .models import NationalHoliday, OpeningHours, SpecialDay

MAX_RANGE_DAYS = 366


def check_times(attrs: dict) -> None:
    opens, closes = attrs.get("opens"), attrs.get("closes")
    if (opens is None) != (closes is None):
        raise serializers.ValidationError({"closes": _("Fill in both times, or neither.")})
    if opens is not None and opens >= closes:
        raise serializers.ValidationError({"closes": _("Closing time must be after opening.")})


class OpeningHoursSerializer(serializers.ModelSerializer):
    opens = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    closes = serializers.TimeField(format="%H:%M", allow_null=True, required=False)

    class Meta:
        model = OpeningHours
        fields = ["weekday", "opens", "closes"]

    def validate(self, attrs):
        check_times(attrs)
        return attrs


class WeeklyHoursSerializer(serializers.Serializer):
    days = OpeningHoursSerializer(many=True)

    def validate_days(self, days):
        if sorted(d["weekday"] for d in days) != list(range(7)):
            raise serializers.ValidationError(_("Send the 7 days of the week."))
        if not any(d.get("opens") for d in days):
            raise serializers.ValidationError(_("The library must open at least one day a week."))
        return days


class SpecialDaySerializer(serializers.ModelSerializer):
    opens = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    closes = serializers.TimeField(format="%H:%M", allow_null=True, required=False)

    class Meta:
        model = SpecialDay
        fields = ["id", "date", "end_date", "opens", "closes", "reason", "for_holiday"]

    def validate(self, attrs):
        merged = {**{f: getattr(self.instance, f) for f in self.Meta.fields if self.instance}}
        merged.update(attrs)
        check_times(merged)
        day, end = merged["date"], merged.get("end_date")
        if self.instance is None and day < timezone.localdate():
            raise serializers.ValidationError({"date": _("Choose today or a later date.")})
        if end is not None:
            if end < day:
                raise serializers.ValidationError({"end_date": _("Must be on or after the start.")})
            if end - day > timedelta(days=MAX_RANGE_DAYS):
                raise serializers.ValidationError({"end_date": _("At most one year at a time.")})
        if merged.get("for_holiday"):
            if merged.get("opens") is None:
                raise serializers.ValidationError({"opens": _("Fill in the hours for this day.")})
            if end is not None or not NationalHoliday.objects.filter(date=day).exists():
                raise serializers.ValidationError({"date": _("Not a national holiday.")})
        elif not merged.get("reason", "").strip():
            raise serializers.ValidationError({"reason": _("Say why (e.g. municipal holiday).")})
        return attrs


class UpcomingSerializer(serializers.Serializer):
    kind = serializers.CharField()
    id = serializers.IntegerField(allow_null=True)
    date = serializers.DateField()
    end_date = serializers.DateField(allow_null=True)
    name = serializers.CharField()
    opens = serializers.TimeField(format="%H:%M", allow_null=True)
    closes = serializers.TimeField(format="%H:%M", allow_null=True)
    usual_opens = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    usual_closes = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
