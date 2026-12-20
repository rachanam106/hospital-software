from decimal import Decimal

from django.db import models
from django.db.models import Sum


class Service(models.Model):
    """Billable service catalogue per clinic."""

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="services")
    code = models.CharField(max_length=32, blank=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=50, blank=True)  # Consultation, Imaging, Procedure, Lab...
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]


class Bill(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ISSUED = "ISSUED", "Issued (unpaid)"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="bills")
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="bills")
    visit = models.ForeignKey("scheduling.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="bills")
    bill_number = models.CharField(max_length=32, editable=False)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    notes = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    cancelled_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["clinic", "bill_number"], name="unique_bill_number")]

    def save(self, *args, **kwargs):
        if not self.bill_number:
            last = (Bill.objects.filter(clinic=self.clinic).order_by("-id")
                    .values_list("bill_number", flat=True).first())
            n = int(last.split("-")[-1]) + 1 if last else 1
            self.bill_number = f"INV-{n:06d}"
        super().save(*args, **kwargs)

    @property
    def subtotal(self) -> Decimal:
        return sum((i.amount for i in self.items.all()), Decimal("0"))

    @property
    def total(self) -> Decimal:
        return max(self.subtotal - self.discount, Decimal("0"))

    @property
    def amount_paid(self) -> Decimal:
        return self.payments.aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def balance(self) -> Decimal:
        return self.total - self.amount_paid

    def refresh_payment_status(self):
        if self.status in (self.Status.DRAFT, self.Status.CANCELLED):
            return
        paid = self.amount_paid
        if paid <= 0:
            self.status = self.Status.ISSUED
        elif paid < self.total:
            self.status = self.Status.PARTIALLY_PAID
        else:
            self.status = self.Status.PAID
        self.save(update_fields=["status"])


class BillItem(models.Model):
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="items")
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL)
    description = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["id"]

    @property
    def amount(self) -> Decimal:
        return self.unit_price * self.quantity


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        CARD = "CARD", "Card"
        OTHER = "OTHER", "Other"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="payments")
    bill = models.ForeignKey(Bill, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.CASH)
    reference = models.CharField(max_length=100, blank=True, help_text="UPI transaction ID etc.")
    received_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
