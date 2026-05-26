"""
会計アプリ - 管理画面設定
"""
from django.contrib import admin
from .models import Category, Transaction, Invoice, InvoiceItem, Receipt


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "category_type", "color", "created_at"]
    list_filter = ["category_type"]
    search_fields = ["name", "description"]


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 1
    fields = ["description", "quantity", "unit_price", "tax_rate"]


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = [
        "invoice_number", "client_name", "issue_date",
        "due_date", "status", "user",
    ]
    list_filter = ["status", "issue_date"]
    search_fields = ["invoice_number", "client_name", "client_email"]
    inlines = [InvoiceItemInline]
    date_hierarchy = "issue_date"


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = [
        "title", "transaction_type", "amount", "category", "date", "user",
    ]
    list_filter = ["transaction_type", "category", "date"]
    search_fields = ["title", "description"]
    date_hierarchy = "date"


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = [
        "receipt_number", "vendor_name", "issue_date", "amount", "category", "user",
    ]
    list_filter = ["category", "issue_date"]
    search_fields = ["receipt_number", "vendor_name", "description"]
    date_hierarchy = "issue_date"
