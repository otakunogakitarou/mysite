"""
シリアライザーのテスト
"""
from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from accounting.models import Category, Transaction, Invoice, InvoiceItem, Receipt
from accounting.serializers import (
    CategorySerializer,
    TransactionSerializer,
    InvoiceSerializer,
    ReceiptSerializer,
)


def make_request(user):
    """ユーザー付きの偽リクエストを作る"""
    factory = APIRequestFactory()
    request = factory.get("/")
    drf_request = Request(request)
    # _user をキャッシュに直接セットし CurrentUserDefault が正しく動作するようにする
    drf_request._user = user
    return drf_request


class CategorySerializerTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.cat = Category.objects.create(
            name="食費", category_type=Category.CategoryType.EXPENSE
        )

    def test_serializes_correctly(self):
        data = CategorySerializer(self.cat).data
        self.assertEqual(data["name"], "食費")
        self.assertEqual(data["category_type"], "expense")
        self.assertEqual(data["transaction_count"], 0)

    def test_transaction_count_reflects_actual_count(self):
        Transaction.objects.create(
            title="t1", transaction_type="expense",
            amount=Decimal("100"), category=self.cat,
            date=date.today(), user=self.user,
        )
        data = CategorySerializer(self.cat).data
        self.assertEqual(data["transaction_count"], 1)

    def test_valid_data_creates_category(self):
        payload = {"name": "交通費", "category_type": "expense", "color": "#007bff"}
        s = CategorySerializer(data=payload)
        self.assertTrue(s.is_valid(), s.errors)
        cat = s.save()
        self.assertEqual(cat.name, "交通費")

    def test_invalid_without_name(self):
        s = CategorySerializer(data={"category_type": "expense"})
        self.assertFalse(s.is_valid())
        self.assertIn("name", s.errors)


class TransactionSerializerTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.income_cat = Category.objects.create(
            name="給与", category_type=Category.CategoryType.INCOME
        )
        self.expense_cat = Category.objects.create(
            name="食費", category_type=Category.CategoryType.EXPENSE
        )
        self.request = make_request(self.user)

    def _payload(self, **overrides):
        base = {
            "title": "テスト収入",
            "transaction_type": "income",
            "amount": "100000.00",
            "category": self.income_cat.pk,
            "date": str(date.today()),
        }
        base.update(overrides)
        return base

    def test_valid_income_transaction(self):
        s = TransactionSerializer(data=self._payload(), context={"request": self.request})
        self.assertTrue(s.is_valid(), s.errors)
        t = s.save()
        self.assertEqual(t.user, self.user)
        self.assertEqual(t.amount, Decimal("100000.00"))

    def test_category_type_mismatch_raises_error(self):
        """収入取引に支出カテゴリを指定するとエラー"""
        payload = self._payload(category=self.expense_cat.pk)
        s = TransactionSerializer(data=payload, context={"request": self.request})
        self.assertFalse(s.is_valid())
        self.assertIn("non_field_errors", s.errors)

    def test_invalid_amount_zero(self):
        payload = self._payload(amount="0.00")
        s = TransactionSerializer(data=payload, context={"request": self.request})
        self.assertFalse(s.is_valid())
        self.assertIn("amount", s.errors)

    def test_category_name_readonly(self):
        t = Transaction.objects.create(
            title="t", transaction_type="income",
            amount=Decimal("1000"), category=self.income_cat,
            date=date.today(), user=self.user,
        )
        data = TransactionSerializer(t, context={"request": self.request}).data
        self.assertEqual(data["category_name"], "給与")

    def test_no_category_allowed(self):
        payload = self._payload(category=None)
        s = TransactionSerializer(data=payload, context={"request": self.request})
        self.assertTrue(s.is_valid(), s.errors)


class InvoiceSerializerTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.request = make_request(self.user)
        self.today = date.today()

    def _payload(self, **overrides):
        base = {
            "invoice_number": "INV-TEST-001",
            "client_name": "株式会社テスト",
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

    def test_create_invoice_with_items(self):
        s = InvoiceSerializer(data=self._payload(), context={"request": self.request})
        self.assertTrue(s.is_valid(), s.errors)
        invoice = s.save()
        self.assertEqual(invoice.items.count(), 1)
        self.assertEqual(invoice.user, self.user)

    def test_due_date_before_issue_date_raises_error(self):
        payload = self._payload(
            issue_date=str(self.today),
            due_date=str(self.today - timedelta(days=1)),
        )
        s = InvoiceSerializer(data=payload, context={"request": self.request})
        self.assertFalse(s.is_valid())
        self.assertIn("due_date", s.errors)

    def test_computed_total_in_serialized_data(self):
        s = InvoiceSerializer(data=self._payload(), context={"request": self.request})
        s.is_valid()
        invoice = s.save()
        data = InvoiceSerializer(invoice, context={"request": self.request}).data
        # 10 * 5000 = 50000 + 5000 (tax) = 55000
        self.assertEqual(Decimal(data["total"]), Decimal("55000.00"))

    def test_update_replaces_items(self):
        s = InvoiceSerializer(data=self._payload(), context={"request": self.request})
        s.is_valid()
        invoice = s.save()

        update_payload = self._payload(
            items=[
                {"description": "保守費", "quantity": "1.00", "unit_price": "10000.00", "tax_rate": "10.00"},
                {"description": "サポート費", "quantity": "2.00", "unit_price": "3000.00", "tax_rate": "10.00"},
            ]
        )
        s2 = InvoiceSerializer(
            invoice, data=update_payload, context={"request": self.request}
        )
        self.assertTrue(s2.is_valid(), s2.errors)
        s2.save()
        self.assertEqual(invoice.items.count(), 2)

    def test_no_items_invoice(self):
        payload = self._payload(items=[])
        s = InvoiceSerializer(data=payload, context={"request": self.request})
        self.assertTrue(s.is_valid(), s.errors)


class ReceiptSerializerTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.category = Category.objects.create(
            name="交通費", category_type=Category.CategoryType.EXPENSE
        )
        self.request = make_request(self.user)

    def _payload(self, **overrides):
        base = {
            "receipt_number": "REC-TEST-001",
            "vendor_name": "JR東日本",
            "issue_date": str(date.today()),
            "amount": "1100.00",
            "tax_amount": "100.00",
            "category": self.category.pk,
        }
        base.update(overrides)
        return base

    def test_valid_receipt(self):
        s = ReceiptSerializer(data=self._payload(), context={"request": self.request})
        self.assertTrue(s.is_valid(), s.errors)
        receipt = s.save()
        self.assertEqual(receipt.user, self.user)

    def test_tax_exceeds_amount_raises_error(self):
        payload = self._payload(amount="100.00", tax_amount="200.00")
        s = ReceiptSerializer(data=payload, context={"request": self.request})
        self.assertFalse(s.is_valid())
        self.assertIn("tax_amount", s.errors)

    def test_amount_before_tax_in_data(self):
        s = ReceiptSerializer(data=self._payload(), context={"request": self.request})
        s.is_valid()
        receipt = s.save()
        data = ReceiptSerializer(receipt, context={"request": self.request}).data
        self.assertEqual(Decimal(data["amount_before_tax"]), Decimal("1000.00"))

    def test_category_name_readonly(self):
        s = ReceiptSerializer(data=self._payload(), context={"request": self.request})
        s.is_valid()
        receipt = s.save()
        data = ReceiptSerializer(receipt, context={"request": self.request}).data
        self.assertEqual(data["category_name"], "交通費")
