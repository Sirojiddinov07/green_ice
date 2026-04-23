from django.urls import path, include
from . import views

# app_name = 'main'

urlpatterns = [

    # Django’ning built-in auth sahifalari
    path('accounts/', include('django.contrib.auth.urls')),

    # Asosiy sahifalar
    path('', views.dashboard, name='dashboard'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Sotuv jarayoni
    path('sale/new/', views.new_sale, name='new_sale'),
    path('sale/receipt/<int:sale_id>/', views.sale_receipt, name='sale_receipt'),
    path('sale/reprint/<int:sale_id>/', views.reprint_receipt, name='reprint_receipt'),
    path('sale/history/', views.sale_history, name='sale_history'),
    path('sale/<int:sale_id>/', views.sale_detail, name='sale_detail'),

    # Ombor boshqaruvi
    path('inventory/', views.inventory_list, name='inventory_list'),
    path('inventory/update/<int:ingredient_id>/', views.update_inventory, name='update_inventory'),
    path('inventory/edit/<int:ingredient_id>/', views.edit_ingredient, name='edit_ingredient'),

    # Mahsulotlar
    path('products/', views.product_list, name='product_list'),
    path('products/toggle/<int:product_id>/', views.toggle_product_status, name='toggle_product_status'),

    # Hisobotlar
    path('reports/', views.report_view, name='reports'),

# Chiqimlar (Expense) - faqat admin (lekin URL'da admin/ yo'q)
    path('expenses/', views.expense_list, name='expense_list'),
    path('expenses/add/', views.expense_add, name='expense_add'),
    path('expenses/edit/<int:expense_id>/', views.expense_edit, name='expense_edit'),
    path('expenses/delete/<int:expense_id>/', views.expense_delete, name='expense_delete'),

# Buyurtmani bekor qilish
    path('cancel-sale/<int:sale_id>/', views.cancel_sale, name='cancel_sale'),
# Chekni printerda chop etish
    path('sale/print/<int:sale_id>/', views.print_receipt_view, name='print_receipt'),
]