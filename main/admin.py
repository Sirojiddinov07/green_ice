from django.contrib import admin
from .models import Ingredient, Product, Recipe, Sale, SaleItem

class RecipeInline(admin.TabularInline):
    model = Recipe
    extra = 1
    # compound turidagi mahsulotlar uchun ko‘rsatiladi

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'product_type', 'selling_price', 'cost_price', 'profit_per_unit']
    list_filter = ['product_type', 'is_active']
    fieldsets = (
        (None, {
            'fields': ('name', 'product_type', 'selling_price', 'is_active')
        }),
        ('Tayyor mahsulot uchun', {
            'fields': ('direct_ingredient',),
            'description': 'Agar "Tayyor" turi tanlansa, ombordagi ingredientni bog‘lang',
            'classes': ('collapse',)
        }),
    )

    def get_inlines(self, request, obj=None):
        if obj and obj.product_type == 'compound':
            return [RecipeInline]
        return []

@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ['name', 'quantity', 'unit', 'price_per_unit', 'total_value']
    list_editable = ['quantity', 'price_per_unit']

from .models import Expense

@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ['amount', 'date', 'comment', 'created_by']
    list_filter = ['date']
    search_fields = ['comment']

admin.site.register(Recipe)
admin.site.register(Sale)
admin.site.register(SaleItem)