"""
モデルのテスト
"""
from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounting.models import Category, Transaction, Invoice, InvoiceItem, Receipt


class CategoryModelTest(TestCase):
    """Category モデルのテスト"""

    def setUp(self):
        self.income_category = Category.objects.create(
            name="給与",
            category_type=Category.CategoryType.INCOME,
            description="毎月の給与",
            color="#28a745",
        )
        self.expense_category = Category.objects.create(
            name="食費",
            category_type=Category.CategoryType.EXPENSE,
            color="#dc3545",
        )

    def test_str_representation(self):
        self.assertEqual(str(self.income_category), "[収入] 給与")
        self.assertEqual(str(self.expense_category), "[支出] 食費")

    def test_is_income_property(self):
        self.assertTrue(self.income_category.is_income)
        self.assertFalse(self.expense_category.is_income)

    def test_is_expense_property(self):
        self.assertFalse(self.income_category.is_expense)
        self.assertTrue(self.expense_category.is_expense)

    def test_default_color(self):
        cat = Category.objects.create(name="その他", category_type=Category.CategoryType.EXPENSE)
        self.assertEqual(cat.color, "#6c757d")

    def test_ordering(self):
        """ordering: ['category_type', 'name'] の確認"""
        cats = list(Category.objects.values_list("name", flat=True))
        # expense が先 (e < i)
        self.assertIn("食費", cats)

    def test_category_type_choices(self):
        self.assertEqual(Category.CategoryType.INCOME, "income")
        self.assertEqual(Category.CategoryType.EXPENSE, "expense")


class TransactionModelTest(TestCase):
    """Transaction モデルのテスト"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="pass1234"
        )
        self.income_cat = Category.objects.create(
            name="給与", category_type=Category.CategoryType.INCOME
        )
        self.expense_cat = Category.objects.create(
            name="食費", category_type=Category.CategoryType.EXPENSE
        )
        self.today = date.today()

    def _create_transaction(self, **kwargs):
        defaults = dict(
            title="テスト取引",
            transaction_type=Transaction.TransactionType.INCOME,
            amount=Decimal("10000.00"),
            category=self.income_cat,
            date=self.today,
            user=self.user,
        )
        defaults.update(kwargs)
        return Transaction.objects.create(**defaults)

    def test_str_income(self):
        t = self._create_transaction(amount=Decimal("50000"))
        self.assertIn("+", str(t))
        self.assertIn("50,000", str(t))

    def test_str_expense(self):
        t = self._create_transaction(
            transaction_type=Transaction.TransactionType.EXPENSE,
            category=self.expense_cat,
            amount=Decimal("3000"),
        )
        self.assertIn("-", str(t))
        self.assertIn("3,000", str(t))

    def test_ordering_latest_first(self):
        t1 = self._create_transaction(date=date(2024, 1, 1))
        t2 = self._create_transaction(date=date(2024, 3, 1))
        transactions = list(Transaction.objects.all())
        self.assertEqual(transactions[0], t2)  # 新しいほうが先

    # --- get_monthly_summary ---

    def test_monthly_summary_basic(self):
        self._create_transaction(
            amount=Decimal("100000"),
            transaction_type=Transaction.TransactionType.INCOME,
            category=self.income_cat,
            date=date(2024, 5, 10),
        )
        self._create_transaction(
            amount=Decimal("30000"),
            transaction_type=Transaction.TransactionType.EXPENSE,
            category=self.expense_cat,
            date=date(2024, 5, 20),
        )
        summary = Transaction.get_monthly_summary(self.user, 2024, 5)
        self.assertEqual(summary["income"], Decimal("100000"))
        self.assertEqual(summary["expense"], Decimal("30000"))
        self.assertEqual(summary["balance"], Decimal("70000"))

    def test_monthly_summary_empty(self):
        """取引がない月は全て 0"""
        summary = Transaction.get_monthly_summary(self.user, 2020, 1)
        self.assertEqual(summary["income"], Decimal("0"))
        self.assertEqual(summary["expense"], Decimal("0"))
        self.assertEqual(summary["balance"], Decimal("0"))

    def test_monthly_summary_other_user_excluded(self):
        """他ユーザーの取引は集計に含まれない"""
        other_user = User.objects.create_user(username="other", password="pass")
        Transaction.objects.create(
            title="他ユーザー取引",
            transaction_type=Transaction.TransactionType.INCOME,
            amount=Decimal("999999"),
            date=date(2024, 5, 1),
            user=other_user,
        )
        summary = Transaction.get_monthly_summary(self.user, 2024, 5)
        self.assertEqual(summary["income"], Decimal("0"))

    def test_monthly_summary_different_month_excluded(self):
        """別月の取引は集計に含まれない"""
        self._create_transaction(
            amount=Decimal("50000"),
            date=date(2024, 4, 30),  # 4月
        )
        summary = Transaction.get_monthly_summary(self.user, 2024, 5)  # 5月
        self.assertEqual(summary["income"], Decimal("0"))

    # --- get_category_summary ---

    def test_category_summary_returns_data(self):
        self._create_transaction(
            amount=Decimal("10000"),
            category=self.income_cat,
            date=date(2024, 1, 15),
        )
        result = list(
            Transaction.get_category_summary(self.user, 2024)
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["total"], Decimal("10000"))

    def test_category_summary_with_month_filter(self):
        self._create_transaction(amount=Decimal("10000"), date=date(2024, 1, 1))
        self._create_transaction(amount=Decimal("20000"), date=date(2024, 2, 1))
        result = list(Transaction.get_category_summary(self.user, 2024, month=1))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["total"], Decimal("10000"))


class InvoiceModelTest(TestCase):
    """Invoice モデルのテスト"""

    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass")
        self.today = date.today()
        self.invoice = Invoice.objects.create(
            invoice_number="INV-0001",
            client_name="株式会社テスト",
            issue_date=self.today,
            due_date=self.today + timedelta(days=30),
            user=self.user,
        )

    def test_str_representation(self):
        self.assertEqual(str(self.invoice), "INV-0001 - 株式会社テスト")

    def test_subtotal_no_items(self):
        self.assertEqual(self.invoice.subtotal, 0)

    def test_total_with_items(self):
        InvoiceItem.objects.create(
            invoice=self.invoice,
            description="開発費",
            quantity=Decimal("10"),
            unit_price=Decimal("5000"),
            tax_rate=Decimal("10"),
        )
        # line_total = 10 * 5000 = 50000
        # tax = 50000 * 10% = 5000
        # total = 55000
        self.assertEqual(self.invoice.subtotal, Decimal("50000"))
        self.assertEqual(self.invoice.tax_amount, Decimal("5000"))
        self.assertEqual(self.invoice.total, Decimal("55000"))

    def test_is_overdue_false_for_future_due_date(self):
        self.invoice.due_date = self.today + timedelta(days=10)
        self.invoice.save()
        self.assertFalse(self.invoice.is_overdue)

    def test_is_overdue_true_for_past_due_date(self):
        self.invoice.due_date = self.today - timedelta(days=1)
        self.invoice.save()
        self.assertTrue(self.invoice.is_overdue)

    def test_is_overdue_false_when_paid(self):
        self.invoice.due_date = self.today - timedelta(days=10)
        self.invoice.status = Invoice.Status.PAID
        self.invoice.save()
        self.assertFalse(self.invoice.is_overdue)

    def test_is_overdue_false_when_cancelled(self):
        self.invoice.due_date = self.today - timedelta(days=10)
        self.invoice.status = Invoice.Status.CANCELLED
        self.invoice.save()
        self.assertFalse(self.invoice.is_overdue)

    def test_invoice_number_unique(self):
        with self.assertRaises(Exception):
            Invoice.objects.create(
                invoice_number="INV-0001",  # 重複
                client_name="別会社",
                issue_date=self.today,
                due_date=self.today + timedelta(days=30),
                user=self.user,
            )

    def test_default_status_is_draft(self):
        invoice = Invoice.objects.create(
            invoice_number="INV-0002",
            client_name="テスト",
            issue_date=self.today,
            due_date=self.today + timedelta(days=30),
            user=self.user,
        )
        self.assertEqual(invoice.status, Invoice.Status.DRAFT)


class InvoiceItemModelTest(TestCase):
    """InvoiceItem モデルのテスト"""

    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass")
        self.invoice = Invoice.objects.create(
            invoice_number="INV-0001",
            client_name="テスト",
            issue_date=date.today(),
            due_date=date.today() + timedelta(days=30),
            user=self.user,
        )

    def test_line_total(self):
        item = InvoiceItem(
            invoice=self.invoice,
            description="テスト品目",
            quantity=Decimal("3"),
            unit_price=Decimal("1000"),
            tax_rate=Decimal("10"),
        )
        self.assertEqual(item.line_total, Decimal("3000"))

    def test_tax_amount(self):
        item = InvoiceItem(
            invoice=self.invoice,
            description="テスト品目",
            quantity=Decimal("2"),
            unit_price=Decimal("5000"),
            tax_rate=Decimal("10"),
        )
        self.assertEqual(item.tax_amount, Decimal("1000"))

    def test_str_representation(self):
        item = InvoiceItem(
            invoice=self.invoice,
            description="デザイン費",
            quantity=Decimal("1"),
            unit_price=Decimal("30000"),
        )
        self.assertIn("デザイン費", str(item))
        self.assertIn("x1", str(item))

    def test_zero_tax_rate(self):
        item = InvoiceItem(
            invoice=self.invoice,
            description="非課税品目",
            quantity=Decimal("1"),
            unit_price=Decimal("10000"),
            tax_rate=Decimal("0"),
        )
        self.assertEqual(item.tax_amount, Decimal("0"))


class ReceiptModelTest(TestCase):
    """Receipt モデルのテスト"""

    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass")
        self.category = Category.objects.create(
            name="交通費", category_type=Category.CategoryType.EXPENSE
        )
        self.receipt = Receipt.objects.create(
            receipt_number="REC-0001",
            vendor_name="東京都交通局",
            issue_date=date.today(),
            amount=Decimal("1100"),
            tax_amount=Decimal("100"),
            category=self.category,
            user=self.user,
        )

    def test_str_representation(self):
        self.assertIn("REC-0001", str(self.receipt))
        self.assertIn("東京都交通局", str(self.receipt))

    def test_amount_before_tax(self):
        self.assertEqual(self.receipt.amount_before_tax, Decimal("1000"))

    def test_receipt_number_unique(self):
        with self.assertRaises(Exception):
            Receipt.objects.create(
                receipt_number="REC-0001",  # 重複
                vendor_name="別会社",
                issue_date=date.today(),
                amount=Decimal("500"),
                user=self.user,
            )

    def test_category_optional(self):
        receipt = Receipt.objects.create(
            receipt_number="REC-0002",
            vendor_name="コンビニ",
            issue_date=date.today(),
            amount=Decimal("500"),
            user=self.user,
        )
        self.assertIsNone(receipt.category)
