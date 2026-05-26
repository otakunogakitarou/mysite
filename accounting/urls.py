"""
会計アプリ - URL設定
"""
from rest_framework.routers import DefaultRouter
from .views import CategoryViewSet, TransactionViewSet, InvoiceViewSet, ReceiptViewSet

router = DefaultRouter()
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"transactions", TransactionViewSet, basename="transaction")
router.register(r"invoices", InvoiceViewSet, basename="invoice")
router.register(r"receipts", ReceiptViewSet, basename="receipt")

urlpatterns = router.urls
