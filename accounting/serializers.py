"""
会計アプリ - シリアライザー
"""
from rest_framework import serializers
from .models import Category, Transaction, Invoice, InvoiceItem, Receipt


class CategorySerializer(serializers.ModelSerializer):
    transaction_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id", "name", "category_type", "description", "color",
            "transaction_count", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_transaction_count(self, obj):
        return obj.transactions.count()


class TransactionSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Transaction
        fields = [
            "id", "title", "transaction_type", "amount", "category",
            "category_name", "date", "description", "user",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, data):
        category = data.get("category")
        transaction_type = data.get("transaction_type")
        if category and category.category_type != transaction_type:
            raise serializers.ValidationError(
                "カテゴリの種類と取引種別が一致しません。"
            )
        return data


class InvoiceItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )
    tax_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )

    class Meta:
        model = InvoiceItem
        fields = [
            "id", "description", "quantity", "unit_price",
            "tax_rate", "line_total", "tax_amount",
        ]


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Invoice
        fields = [
            "id", "invoice_number", "client_name", "client_address",
            "client_email", "issue_date", "due_date", "status", "notes",
            "items", "subtotal", "tax_amount", "total", "is_overdue",
            "user", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, data):
        issue_date = data.get("issue_date")
        due_date = data.get("due_date")
        if issue_date and due_date and due_date < issue_date:
            raise serializers.ValidationError(
                {"due_date": "支払期限は発行日以降の日付を設定してください。"}
            )
        return data

    def create(self, validated_data):
        items_data = validated_data.pop("items")
        invoice = Invoice.objects.create(**validated_data)
        for item_data in items_data:
            InvoiceItem.objects.create(invoice=invoice, **item_data)
        return invoice

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if items_data is not None:
            instance.items.all().delete()
            for item_data in items_data:
                InvoiceItem.objects.create(invoice=instance, **item_data)
        return instance


class ReceiptSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    amount_before_tax = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Receipt
        fields = [
            "id", "receipt_number", "vendor_name", "issue_date",
            "amount", "tax_amount", "amount_before_tax",
            "category", "category_name", "description",
            "user", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, data):
        amount = data.get("amount", 0)
        tax_amount = data.get("tax_amount", 0)
        if tax_amount > amount:
            raise serializers.ValidationError(
                {"tax_amount": "消費税額が合計金額を超えています。"}
            )
        return data


class MonthlySummarySerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    income = serializers.DecimalField(max_digits=14, decimal_places=2)
    expense = serializers.DecimalField(max_digits=14, decimal_places=2)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
