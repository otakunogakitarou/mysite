"""
ビュー (API エンドポイント) のテスト
"""
import json
from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status

from accounting.models import Category, Transaction, Invoice, InvoiceItem, Receipt


class BaseAPITest(TestCase):
    """共通セットアップ"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass123")
        self.other_user = User.objects.create_user(username="other", password="pass123")
        self.client.force_authenticate(user=self.user)
        self.today = date.today()

    def _income_cat(self, name="給与"):
        return Category.objects.create(name=name, category_type=Category.CategoryType.INCOME)

    def _expense_cat(self, name="食費"):
        return Category.objects.create(name=name, category_type=Category.CategoryType.EXPENSE)


# ──────────────────────────────────────────────
#  Category API
# ──────────────────────────────────────────────
class CategoryViewSetTest(BaseAPITest):

    def test_list_categories(self):
        Category.objects.create(name="給与", category_type="income")
        Category.objects.create(name="食費", category_type="expense")
        res = self.client.get("/api/v1/categories/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 2)

    def test_create_category(self):
        payload = {"name": "交通費", "category_type": "expense", "color": "#ff5733"}
        res = self.client.post("/api/v1/categories/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["name"], "交通費")

    def test_update_category(self):
        cat = Category.objects.create(name="OLD", category_type="expense")
        res = self.client.patch(
            f"/api/v1/categories/{cat.pk}/",
            {"name": "NEW"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["name"], "NEW")

    def test_delete_category(self):
        cat = Category.objects.create(name="削除対象", category_type="income")
        res = self.client.delete(f"/api/v1/categories/{cat.pk}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Category.objects.filter(pk=cat.pk).exists())

    def test_filter_by_category_type(self):
        Category.objects.create(name="給与", category_type="income")
        Category.objects.create(name="食費", category_type="expense")
        res = self.client.get("/api/v1/categories/?category_type=income")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["name"], "給与")

    def test_search_category(self):
        Category.objects.create(name="食費", category_type="expense")
        Category.objects.create(name="交通費", category_type="expense")
        res = self.client.get("/api/v1/categories/?search=交通")
        self.assertEqual(res.data["count"], 1)

    def test_unauthenticated_access_denied(self):
        self.client.logout()
        res = self.client.get("/api/v1/categories/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)


# ──────────────────────────────────────────────
#  Transaction API
# ──────────────────────────────────────────────
class TransactionViewSetTest(BaseAPITest):

    def test_list_returns_only_own_transactions(self):
        cat = self._income_cat()
        Transaction.objects.create(
            title="自分の取引", transaction_type="income",
            amount=Decimal("1000"), category=cat,
            date=self.today, user=self.user,
        )
        Transaction.objects.create(
            title="他人の取引", transaction_type="income",
            amount=Decimal("2000"), category=cat,
            date=self.today, user=self.other_user,
        )
        res = self.client.get("/api/v1/transactions/")
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["title"], "自分の取引")

    def test_create_transaction(self):
        cat = self._income_cat()
        payload = {
            "title": "給与",
            "transaction_type": "income",
            "amount": "250000.00",
            "category": cat.pk,
            "date": str(self.today),
        }
        res = self.client.post("/api/v1/transactions/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(res.data["amount"]), Decimal("250000.00"))

    def test_create_fails_with_wrong_category_type(self):
        expense_cat = self._expense_cat()
        payload = {
            "title": "給与",
            "transaction_type": "income",  # income だが expense カテゴリ
            "amount": "100000",
            "category": expense_cat.pk,
            "date": str(self.today),
        }
        res = self.client.post("/api/v1/transactions/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_edit_other_users_transaction(self):
        cat = self._income_cat()
        t = Transaction.objects.create(
            title="他人の取引", transaction_type="income",
            amount=Decimal("1000"), category=cat,
            date=self.today, user=self.other_user,
        )
        res = self.client.patch(f"/api/v1/transactions/{t.pk}/", {"title": "改ざん"})
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_own_transaction(self):
        cat = self._income_cat()
        t = Transaction.objects.create(
            title="削除対象", transaction_type="income",
            amount=Decimal("1000"), category=cat,
            date=self.today, user=self.user,
        )
        res = self.client.delete(f"/api/v1/transactions/{t.pk}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

    # --- monthly_summary ---

    def test_monthly_summary_current_month(self):
        cat = self._income_cat()
        Transaction.objects.create(
            title="給与", transaction_type="income",
            amount=Decimal("300000"), category=cat,
            date=self.today, user=self.user,
        )
        res = self.client.get(
            f"/api/v1/transactions/summary/?year={self.today.year}&month={self.today.month}"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(res.data["income"]), Decimal("300000"))
        self.assertEqual(Decimal(res.data["expense"]), Decimal("0"))
        self.assertEqual(Decimal(res.data["balance"]), Decimal("300000"))

    def test_monthly_summary_invalid_year(self):
        res = self.client.get("/api/v1/transactions/summary/?year=abc&month=1")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_monthly_summary_invalid_month(self):
        res = self.client.get("/api/v1/transactions/summary/?year=2024&month=13")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_monthly_summary_defaults_to_current_month(self):
        res = self.client.get("/api/v1/transactions/summary/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["year"], self.today.year)
        self.assertEqual(res.data["month"], self.today.month)

    # --- category_summary ---

    def test_category_summary_returns_data(self):
        cat = self._expense_cat("食費")
        Transaction.objects.create(
            title="ランチ", transaction_type="expense",
            amount=Decimal("1200"), category=cat,
            date=self.today, user=self.user,
        )
        res = self.client.get(f"/api/v1/transactions/category-summary/?year={self.today.year}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(len(res.data) >= 1)

    def test_category_summary_invalid_month(self):
        res = self.client.get("/api/v1/transactions/category-summary/?year=2024&month=99")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_category_summary_invalid_year(self):
        res = self.client.get("/api/v1/transactions/category-summary/?year=xyz")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


# ──────────────────────────────────────────────
#  Invoice API
# ──────────────────────────────────────────────
class InvoiceViewSetTest(BaseAPITest):

    def _invoice_payload(self, number="INV-TEST-001", **overrides):
        base = {
            "invoice_number": number,
            "client_name": "テスト株式会社",
            "issue_date": str(self.today),
            "due_date": str(self.today + timedelta(days=30)),
            "items": [
                {
                    "description": "開発費",
                    "quantity": "10.00",
                    "unit_price": "5000.00",
                    "tax_rate": "10.00",
                }
            ],
        }
        base.update(overrides)
        return base

    def _create_invoice(self, user=None, number="INV-001"):
        user = user or self.user
        inv = Invoice.objects.create(
            invoice_number=number,
            client_name="テスト",
            issue_date=self.today,
            due_date=self.today + timedelta(days=30),
            user=user,
        )
        InvoiceItem.objects.create(
            invoice=inv, description="開発費",
            quantity=Decimal("1"), unit_price=Decimal("10000"), tax_rate=Decimal("10"),
        )
        return inv

    def test_list_returns_only_own_invoices(self):
        self._create_invoice(user=self.user, number="INV-001")
        self._create_invoice(user=self.other_user, number="INV-002")
        res = self.client.get("/api/v1/invoices/")
        self.assertEqual(res.data["count"], 1)

    def test_create_invoice(self):
        res = self.client.post(
            "/api/v1/invoices/", self._invoice_payload(), format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["client_name"], "テスト株式会社")
        self.assertEqual(len(res.data["items"]), 1)

    def test_due_date_before_issue_date_rejected(self):
        payload = self._invoice_payload(
            due_date=str(self.today - timedelta(days=1))
        )
        res = self.client.post("/api/v1/invoices/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_mark_paid(self):
        inv = self._create_invoice()
        res = self.client.post(f"/api/v1/invoices/{inv.pk}/mark-paid/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "paid")

    def test_mark_paid_fails_when_cancelled(self):
        inv = self._create_invoice()
        inv.status = Invoice.Status.CANCELLED
        inv.save()
        res = self.client.post(f"/api/v1/invoices/{inv.pk}/mark-paid/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_invoice(self):
        inv = self._create_invoice()
        res = self.client.post(f"/api/v1/invoices/{inv.pk}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "cancelled")

    def test_cancel_fails_when_paid(self):
        inv = self._create_invoice()
        inv.status = Invoice.Status.PAID
        inv.save()
        res = self.client.post(f"/api/v1/invoices/{inv.pk}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filter_by_status(self):
        inv1 = self._create_invoice(number="INV-001")
        inv2 = self._create_invoice(number="INV-002")
        inv2.status = Invoice.Status.PAID
        inv2.save()
        res = self.client.get("/api/v1/invoices/?status=paid")
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["invoice_number"], "INV-002")

    def test_cannot_access_other_users_invoice(self):
        inv = self._create_invoice(user=self.other_user, number="INV-OTHER")
        res = self.client.get(f"/api/v1/invoices/{inv.pk}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


# ──────────────────────────────────────────────
#  Receipt API
# ──────────────────────────────────────────────
class ReceiptViewSetTest(BaseAPITest):

    def setUp(self):
        super().setUp()
        self.category = Category.objects.create(
            name="交通費", category_type=Category.CategoryType.EXPENSE
        )

    def _receipt_payload(self, number="REC-TEST-001", **overrides):
        base = {
            "receipt_number": number,
            "vendor_name": "東京メトロ",
            "issue_date": str(self.today),
            "amount": "220.00",
            "tax_amount": "20.00",
            "category": self.category.pk,
        }
        base.update(overrides)
        return base

    def _create_receipt(self, user=None, number="REC-001"):
        return Receipt.objects.create(
            receipt_number=number,
            vendor_name="テスト",
            issue_date=self.today,
            amount=Decimal("1100"),
            tax_amount=Decimal("100"),
            category=self.category,
            user=user or self.user,
        )

    def test_list_own_receipts(self):
        self._create_receipt(user=self.user, number="REC-001")
        self._create_receipt(user=self.other_user, number="REC-002")
        res = self.client.get("/api/v1/receipts/")
        self.assertEqual(res.data["count"], 1)

    def test_create_receipt(self):
        res = self.client.post(
            "/api/v1/receipts/", self._receipt_payload(), format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["vendor_name"], "東京メトロ")

    def test_tax_amount_exceeds_total_rejected(self):
        payload = self._receipt_payload(amount="100.00", tax_amount="200.00")
        res = self.client.post("/api/v1/receipts/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_receipt(self):
        rec = self._create_receipt()
        res = self.client.patch(
            f"/api/v1/receipts/{rec.pk}/",
            {"vendor_name": "更新済み"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["vendor_name"], "更新済み")

    def test_delete_own_receipt(self):
        rec = self._create_receipt()
        res = self.client.delete(f"/api/v1/receipts/{rec.pk}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

    def test_cannot_access_other_users_receipt(self):
        rec = self._create_receipt(user=self.other_user, number="REC-OTHER")
        res = self.client.get(f"/api/v1/receipts/{rec.pk}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_unauthenticated_access_denied(self):
        self.client.force_authenticate(user=None)
        res = self.client.get("/api/v1/receipts/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
