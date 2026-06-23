from rest_framework import serializers


class ReadOnlyModelSerializer(serializers.ModelSerializer):
    def get_fields(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN201
        fields = super().get_fields(*args, **kwargs)
        for field in fields:
            fields[field].read_only = True
        return fields

    def update(self, instance, validated_data):  # noqa: ANN001, ANN201
        raise NotImplementedError

    def create(self, validated_data):  # noqa: ANN001, ANN201
        raise NotImplementedError
