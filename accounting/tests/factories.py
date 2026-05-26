"""
テスト用ファクトリー (factory_boy)
"""
import factory
from factory.django import DjangoModelFactory
from django.contrib.auth.models import User
from accounting.models import Category, Transaction, Invoice, InvoiceItem, Receipt


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda o: f"{o.username}@example.com")
    password = factory.PostGenerationMethodCall("set_password", "password123")


class CategoryFactory(DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f"カテゴリ{n}")
    category_type = Category.CategoryType.EXPENSE
    description = factory.Faker("text", max_nb_chars=100, locale="ja_JP")
    color = "#6c757d"


class IncomeCategoryFactory(CategoryFactory):
    category_type = Category.CategoryType.INCOME
    name = factory.Sequence(lambda n: f"収入カテゴリ{n}")


class ExpenseCategoryFactory(CategoryFactory):
    category_type = Category.CategoryType.EXPENSE
    name = factory.Sequence(lambda n: f"支出カテゴリ{n}")


class TransactionFactory(DjangoModelFactory):
    class Meta:
        model = Transaction

    title = factory.Sequence(lambda n: f"取引{n}")
    transaction_type = Transaction.TransactionType.EXPENSE
    amount = factory.Faker(
        "pydecimal", left_digits=5, right_digits=2, positive=True
    )
    category = factory.SubFactory(ExpenseCategoryFactory)
    date = factory.Faker("date_this_year")
    description = factory.Faker("text", max_nb_chars=200, locale="ja_JP")
    user = factory.SubFactory(UserFactory)


class IncomeTransactionFactory(TransactionFactory):
    transaction_type = Transaction.TransactionType.INCOME
    category = factory.SubFactory(IncomeCategoryFactory)


class InvoiceFactory(DjangoModelFactory):
    class Meta:
        model = Invoice

    invoice_number = factory.Sequence(lambda n: f"INV-{n:04d}")
    client_name = factory.Faker("company", locale="ja_JP")
    client_address = factory.Faker("address", locale="ja_JP")
    client_email = factory.Faker("email")
    issue_date = factory.Faker("date_this_year")
    due_date = factory.LazyAttribute(
        lambda o: factory.Faker("date_between", start_date=o.issue_date).generate({})
    )
    status = Invoice.Status.DRAFT
    user = factory.SubFactory(UserFactory)


class InvoiceItemFactory(DjangoModelFactory):
    class Meta:
        model = InvoiceItem

    invoice = factory.SubFactory(InvoiceFactory)
    description = factory.Sequence(lambda n: f"品目{n}")
    quantity = factory.Faker(
        "pydecimal", left_digits=3, right_digits=2, positive=True
    )
    unit_price = factory.Faker(
        "pydecimal", left_digits=5, right_digits=2, positive=True
    )
    tax_rate = factory.Faker(
        "pydecimal", left_digits=2, right_digits=2, positive=True,
        min_value=0, max_value=30
    )


class ReceiptFactory(DjangoModelFactory):
    class Meta:
        model = Receipt

    receipt_number = factory.Sequence(lambda n: f"REC-{n:04d}")
    vendor_name = factory.Faker("company", locale="ja_JP")
    issue_date = factory.Faker("date_this_year")
    amount = factory.Faker(
        "pydecimal", left_digits=5, right_digits=2, positive=True
    )
    tax_amount = factory.LazyAttribute(lambda o: o.amount * factory.Faker(
        "pydecimal", left_digits=1, right_digits=2, min_value=0, max_value=0.1
    ).generate({}))
    category = factory.SubFactory(ExpenseCategoryFactory)
    description = factory.Faker("text", max_nb_chars=200, locale="ja_JP")
    user = factory.SubFactory(UserFactory)
