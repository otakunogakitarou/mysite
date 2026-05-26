"""
会計アプリ - ビュー定義
"""
from datetime import date
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import Category, Transaction, Invoice, Receipt
from .serializers import (
    CategorySerializer,
    TransactionSerializer,
    InvoiceSerializer,
    ReceiptSerializer,
    MonthlySummarySerializer,
)


class CategoryViewSet(viewsets.ModelViewSet):
    """カテゴリの CRUD"""

    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["category_type"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        return Category.objects.all()


class TransactionViewSet(viewsets.ModelViewSet):
    """取引の CRUD + 月次サマリー"""

    serializer_class = TransactionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["transaction_type", "category", "date"]
    search_fields = ["title", "description"]
    ordering_fields = ["date", "amount", "created_at"]

    def get_queryset(self):
        return Transaction.objects.filter(user=self.request.user).select_related(
            "category"
        )

    @action(detail=False, methods=["get"], url_path="summary")
    def monthly_summary(self, request):
        """月次収支サマリーを返す（?year=2024&month=1）"""
        today = date.today()
        try:
            year = int(request.query_params.get("year", today.year))
            month = int(request.query_params.get("month", today.month))
        except (ValueError, TypeError):
            return Response(
                {"error": "year と month は整数で指定してください。"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not (1 <= month <= 12):
            return Response(
                {"error": "month は 1〜12 の範囲で指定してください。"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        summary = Transaction.get_monthly_summary(request.user, year, month)
        data = {"year": year, "month": month, **summary}
        serializer = MonthlySummarySerializer(data)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="category-summary")
    def category_summary(self, request):
        """カテゴリ別集計（?year=2024&month=1）"""
        today = date.today()
        try:
            year = int(request.query_params.get("year", today.year))
        except (ValueError, TypeError):
            return Response(
                {"error": "year は整数で指定してください。"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        month_str = request.query_params.get("month")
        month = None
        if month_str:
            try:
                month = int(month_str)
                if not (1 <= month <= 12):
                    raise ValueError
            except (ValueError, TypeError):
                return Response(
                    {"error": "month は 1〜12 の範囲で指定してください。"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        summary = Transaction.get_category_summary(request.user, year, month)
        return Response(list(summary))


class InvoiceViewSet(viewsets.ModelViewSet):
    """請求書の CRUD"""

    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status"]
    search_fields = ["invoice_number", "client_name", "client_email"]
    ordering_fields = ["issue_date", "due_date", "created_at"]

    def get_queryset(self):
        return Invoice.objects.filter(user=self.request.user).prefetch_related("items")

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        """請求書を支払済にする"""
        invoice = self.get_object()
        if invoice.status == Invoice.Status.CANCELLED:
            return Response(
                {"error": "キャンセル済の請求書は変更できません。"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice.status = Invoice.Status.PAID
        invoice.save()
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        """請求書をキャンセルする"""
        invoice = self.get_object()
        if invoice.status == Invoice.Status.PAID:
            return Response(
                {"error": "支払済の請求書はキャンセルできません。"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice.status = Invoice.Status.CANCELLED
        invoice.save()
        return Response(self.get_serializer(invoice).data)


class ReceiptViewSet(viewsets.ModelViewSet):
    """領収書の CRUD"""

    serializer_class = ReceiptSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["category", "issue_date"]
    search_fields = ["receipt_number", "vendor_name", "description"]
    ordering_fields = ["issue_date", "amount", "created_at"]

    def get_queryset(self):
        return Receipt.objects.filter(user=self.request.user).select_related("category")
