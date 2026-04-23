from django.db import models
from django.utils import timezone
from decimal import Decimal

class Ingredient(models.Model):
    name = models.CharField(max_length=100, unique=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    unit = models.CharField(max_length=20)
    price_per_unit = models.DecimalField(max_digits=10, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} – {self.quantity} {self.unit}"

    def total_value(self):
        return self.quantity * self.price_per_unit

class Product(models.Model):
    PRODUCT_TYPES = (
        ('compound', 'Tarkibli (recipe)'),
        ('simple', 'Tayyor (ingredient)'),
    )
    name = models.CharField(max_length=100)
    product_type = models.CharField(max_length=10, choices=PRODUCT_TYPES, default='compound')
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    # Faqat 'simple' turi uchun – qaysi ingredient to‘g‘ridan-to‘g‘ri sotiladi
    direct_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.SET_NULL, null=True, blank=True,
        help_text="Agar tayyor mahsulot bo‘lsa, ombordagi ingredientni tanlang"
    )

    def __str__(self):
        return f"{self.name} ({self.get_product_type_display()})"

    def cost_price(self):
        """Tannarx – tarkibli bo‘lsa recipe bo‘yicha, tayyor bo‘lsa ingredient narxi"""
        if self.product_type == 'simple' and self.direct_ingredient:
            return self.direct_ingredient.price_per_unit
        elif self.product_type == 'compound':
            total = Decimal('0')
            for recipe in self.recipe_set.all():
                total += recipe.ingredient.price_per_unit * recipe.quantity_needed
            return total
        return Decimal('0')

    def profit_per_unit(self):
        return self.selling_price - self.cost_price()

    def check_stock(self, quantity=1):
        """Mahsulotni sotish uchun omborda yetarli ingrediyentlar bormi?"""
        if self.product_type == 'simple' and self.direct_ingredient:
            needed = quantity  # 1 dona mahsulot = 1 birlik ingredient
            return self.direct_ingredient.quantity >= needed
        elif self.product_type == 'compound':
            for recipe in self.recipe_set.all():
                needed = recipe.quantity_needed * quantity
                if recipe.ingredient.quantity < needed:
                    return False
            return True
        return False

    def reduce_stock(self, quantity=1):
        """Sotilganda ombordan kamaytirish"""
        if self.product_type == 'simple' and self.direct_ingredient:
            self.direct_ingredient.quantity -= quantity
            self.direct_ingredient.save()
        elif self.product_type == 'compound':
            for recipe in self.recipe_set.all():
                needed = recipe.quantity_needed * quantity
                recipe.ingredient.quantity -= needed
                recipe.ingredient.save()

class Recipe(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE)
    quantity_needed = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        unique_together = ('product', 'ingredient')

    def __str__(self):
        return f"{self.product.name} → {self.ingredient.name}: {self.quantity_needed} {self.ingredient.unit}"


class Sale(models.Model):
    STATUS_CHOICES = (
        ('active', 'Faol'),
        ('cancelled', 'Bekor qilingan'),
    )

    date = models.DateTimeField(default=timezone.now)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    profit = models.DecimalField(max_digits=10, decimal_places=2, default=0, editable=False)
    note = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', verbose_name="Holati")
    cancelled_at = models.DateTimeField(null=True, blank=True, verbose_name="Bekor qilingan sana")
    cancelled_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='cancelled_sales', verbose_name="Bekor qilgan")

    def calculate_profit(self):
        """Foydani hisoblash"""
        total_profit = Decimal('0')
        for item in self.items.all():
            total_profit += item.profit
        return total_profit

    def reduce_inventory(self):
        """Omborni kamaytirish"""
        from django.db import transaction
        with transaction.atomic():
            for item in self.items.all():
                item.product.reduce_stock(item.quantity)

    def restore_inventory(self):
        """Bekor qilinganda omborni tiklash"""
        from django.db import transaction
        with transaction.atomic():
            for item in self.items.all():
                # Ombor miqdorini qaytarish
                if item.product.product_type == 'simple' and item.product.direct_ingredient:
                    item.product.direct_ingredient.quantity += item.quantity
                    item.product.direct_ingredient.save()
                elif item.product.product_type == 'compound':
                    for recipe in item.product.recipe_set.all():
                        returned_qty = recipe.quantity_needed * item.quantity
                        recipe.ingredient.quantity += returned_qty
                        recipe.ingredient.save()

    def save(self, *args, **kwargs):
        """Saqlash"""
        is_new = self.pk is None

        if not is_new:
            # Faqat mavjud sotuv uchun profit hisobla
            old_sale = Sale.objects.get(pk=self.pk)
            if old_sale.status == 'active' and self.status == 'cancelled':
                # Bekor qilinayotganda profitni 0 ga tengla
                self.profit = Decimal('0')
            else:
                self.profit = self.calculate_profit()

        super().save(*args, **kwargs)

    def __str__(self):
        status_icon = "✅" if self.status == 'active' else "❌"
        return f"{status_icon} Sotuv #{self.id} – {self.date.strftime('%Y-%m-%d %H:%M')}"
class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    price_at_sale = models.DecimalField(max_digits=10, decimal_places=2)
    profit = models.DecimalField(max_digits=10, decimal_places=2, editable=False)

    def save(self, *args, **kwargs):
        self.price_at_sale = self.product.selling_price
        self.profit = self.product.profit_per_unit() * self.quantity
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product.name} x{self.quantity}"


class Expense(models.Model):
    amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Summa")
    date = models.DateField(default=timezone.now, verbose_name="Sana")
    comment = models.TextField(blank=True, null=True, verbose_name="Izoh")
    created_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True,
                                   verbose_name="Kim qo'shdi")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        verbose_name = "Chiqim"
        verbose_name_plural = "Chiqimlar"

    def __str__(self):
        return f"{self.amount} so'm - {self.date}"