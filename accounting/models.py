"""
会計アプリ - モデル定義
"""
from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.utils import timezone


class Category(models.Model):
    """取引カテゴリ"""

    class CategoryType(models.TextChoices):
        INCOME = "income", "収入"
        EXPENSE = "expense", "支出"

    name = models.CharField("カテゴリ名", max_length=100)
    category_type = models.CharField(
        "種類", max_length=10, choices=CategoryType.choices
    )
    description = models.TextField("説明", blank=True)
    color = models.CharField("色 (HEX)", max_length=7, default="#6c757d")
    created_at = models.DateTimeField("作成日時", auto_now_add=True)
    updated_at = models.DateTimeField("更新日時", auto_now=True)

    class Meta:
        verbose_name = "カテゴリ"
        verbose_name_plural = "カテゴリ一覧"
        ordering = ["category_type", "name"]

    def __str__(self):
        return f"[{self.get_category_type_display()}] {self.name}"

    @property
    def is_income(self):
        return self.category_type == self.CategoryType.INCOME

    @property
    def is_expense(self):
        return self.category_type == self.CategoryType.EXPENSE


class Transaction(models.Model):
    """収入・支出の取引記録"""

    class TransactionType(models.TextChoices):
        INCOME = "income", "収入"
        EXPENSE = "expense", "支出"

    title = models.CharField("タイトル", max_length=200)
    transaction_type = models.CharField(
        "取引種別", max_length=10, choices=TransactionType.choices
    )
    amount = models.DecimalField(
        "金額",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="カテゴリ",
    )
    date = models.DateField("取引日")
    description = models.TextField("備考", blank=True)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="transactions",
        verbose_name="ユーザー",
    )
    created_at = models.DateTimeField("作成日時", auto_now_add=True)
    updated_at = models.DateTimeField("更新日時", auto_now=True)

    class Meta:
        verbose_name = "取引"
        verbose_name_plural = "取引一覧"
        ordering = ["-date", "-created_at"]

    def __str__(self):
        sign = "+" if self.transaction_type == self.TransactionType.INCOME else "-"
        return f"{self.date} {sign}¥{self.amount:,.0f} {self.title}"

    @classmethod
    def get_monthly_summary(cls, user, year, month):
        """指定月の収入・支出合計を返す"""
        qs = cls.objects.filter(user=user, date__year=year, date__month=month)
        income = qs.filter(
            transaction_type=cls.TransactionType.INCOME
        ).aggregate(total=models.Sum("amount"))["total"] or Decimal("0")
        expense = qs.filter(
            transaction_type=cls.TransactionType.EXPENSE
        ).aggregate(total=models.Sum("amount"))["total"] or Decimal("0")
        return {
            "income": income,
            "expense": expense,
            "balance": income - expense,
        }

    @classmethod
    def get_category_summary(cls, user, year, month=None):
        """カテゴリ別集計を返す"""
        qs = cls.objects.filter(user=user, date__year=year)
        if month:
            qs = qs.filter(date__month=month)
        return (
            qs.values("category__name", "transaction_type")
            .annotate(total=models.Sum("amount"))
            .order_by("transaction_type", "-total")
        )


class Invoice(models.Model):
    """請求書"""

    class Status(models.TextChoices):
        DRAFT = "draft", "下書き"
        SENT = "sent", "送付済"
        PAID = "paid", "支払済"
        OVERDUE = "overdue", "期限超過"
        CANCELLED = "cancelled", "キャンセル"

    invoice_number = models.CharField("請求書番号", max_length=50, unique=True)
    client_name = models.CharField("取引先名", max_length=200)
    client_address = models.TextField("取引先住所", blank=True)
    client_email = models.EmailField("取引先メール", blank=True)
    issue_date = models.DateField("発行日")
    due_date = models.DateField("支払期限")
    status = models.CharField(
        "ステータス", max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    notes = models.TextField("備考", blank=True)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="invoices",
        verbose_name="ユーザー",
    )
    created_at = models.DateTimeField("作成日時", auto_now_add=True)
    updated_at = models.DateTimeField("更新日時", auto_now=True)

    class Meta:
        verbose_name = "請求書"
        verbose_name_plural = "請求書一覧"
        ordering = ["-issue_date", "-created_at"]

    def __str__(self):
        return f"{self.invoice_number} - {self.client_name}"

    @property
    def subtotal(self):
        return sum(item.line_total for item in self.items.all())

    @property
    def tax_amount(self):
        return sum(item.tax_amount for item in self.items.all())

    @property
    def total(self):
        return self.subtotal + self.tax_amount

    @property
    def is_overdue(self):
        return (
            self.status not in [self.Status.PAID, self.Status.CANCELLED]
            and self.due_date < timezone.localdate()
        )


class InvoiceItem(models.Model):
    """請求書明細"""

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="請求書",
    )
    description = models.CharField("品目・説明", max_length=300)
    quantity = models.DecimalField(
        "数量",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    unit_price = models.DecimalField(
        "単価",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    tax_rate = models.DecimalField(
        "税率(%)", max_digits=5, decimal_places=2, default=Decimal("10.00")
    )

    class Meta:
        verbose_name = "請求明細"
        verbose_name_plural = "請求明細一覧"

    def __str__(self):
        return f"{self.description} x{self.quantity}"

    @property
    def line_total(self):
        return self.quantity * self.unit_price

    @property
    def tax_amount(self):
        return self.line_total * (self.tax_rate / Decimal("100"))


class Receipt(models.Model):
    """領収書"""

    receipt_number = models.CharField("領収書番号", max_length=50, unique=True)
    vendor_name = models.CharField("仕入先・支払先", max_length=200)
    issue_date = models.DateField("発行日")
    amount = models.DecimalField(
        "金額（税込）",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    tax_amount = models.DecimalField(
        "消費税額",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="receipts",
        verbose_name="カテゴリ",
    )
    description = models.TextField("品目・備考", blank=True)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="receipts",
        verbose_name="ユーザー",
    )
    created_at = models.DateTimeField("作成日時", auto_now_add=True)
    updated_at = models.DateTimeField("更新日時", auto_now=True)

    class Meta:
        verbose_name = "領収書"
        verbose_name_plural = "領収書一覧"
        ordering = ["-issue_date", "-created_at"]

    def __str__(self):
        return f"{self.receipt_number} - {self.vendor_name} ¥{self.amount:,.0f}"

    @property
    def amount_before_tax(self):
        return self.amount - self.tax_amount
