from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Q
from decimal import Decimal
from datetime import datetime, timedelta
from .models import Product, Ingredient, Sale, SaleItem, Recipe
from django.db import transaction
from django.contrib.auth.decorators import login_required, user_passes_test

from .models import Expense
from django.db.models import Sum


# ==================== CUSTOM DECORATORS ====================

def admin_required(view_func):
    """Faqat admin (is_staff=True) uchun ruxsat"""
    actual_decorator = user_passes_test(
        lambda u: u.is_authenticated and u.is_staff,
        login_url='/accounts/login/',
        redirect_field_name=None
    )
    return actual_decorator(view_func)


def cashier_or_admin_required(view_func):
    """Kassir yoki admin uchun ruxsat (kassir cashier guruhida bo'lishi kerak)"""

    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('/accounts/login/')

        # Admin (is_staff) yoki cashier guruhida bo'lsa
        if request.user.is_staff or request.user.groups.filter(name='cashier').exists():
            return view_func(request, *args, **kwargs)

        messages.error(request, "Sizga bu sahifaga kirish ruxsati berilmagan!")
        return redirect('dashboard')

    return wrapper


def cashier_only_required(view_func):
    """Faqat kassir (cashier guruhida, admin emas) uchun ruxsat"""

    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('/accounts/login/')

        # Faqat cashier guruhida, lekin admin emas
        if request.user.groups.filter(name='cashier').exists() and not request.user.is_staff:
            return view_func(request, *args, **kwargs)

        messages.error(request, "Bu amal faqat kassir uchun!")
        return redirect('dashboard')

    return wrapper


# ==================== ASOSIY VIEW'LAR ====================


def dashboard(request):
    """Boshqaruv paneli - asosiy statistika"""
    today = timezone.now().date()
    today_sales = Sale.objects.filter(date__date=today)

    # Bugungi statistika
    today_revenue = today_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    today_profit = today_sales.aggregate(Sum('profit'))['profit__sum'] or Decimal('0')
    today_sales_count = today_sales.count()
    active_sales_count = Sale.objects.filter(status='active').count()
    cancelled_sales_count = Sale.objects.filter(status='cancelled').count()
    # Oylik chiqimlar (shu oyning 1-sanasi dan bugungi kungacha)
    start_of_month = today.replace(day=1)
    monthly_expenses = Expense.objects.filter(date__gte=start_of_month, date__lte=today).aggregate(Sum('amount'))[
                           'amount__sum'] or Decimal('0')

    # Kam zaxiradagi mahsulotlar
    low_stock_ingredients = Ingredient.objects.filter(quantity__lt=10)

    # So'nggi 5 ta sotuv
    recent_sales = Sale.objects.all().order_by('-date')[:5]

    context = {
        'today_revenue': today_revenue,
        'today_profit': today_profit,
        'today_sales_count': today_sales_count,
        'low_stock_ingredients': low_stock_ingredients,
        'recent_sales': recent_sales,
        'active_sales_count': active_sales_count,
        'cancelled_sales_count' : cancelled_sales_count,
        'monthly_expenses' : monthly_expenses,

    }
    return render(request, 'cafe/dashboard.html', context)


def check_stock(self, quantity=1):
    """Mahsulotni sotish uchun omborda yetarli ingrediyentlar bormi?
    Return: (is_enough, missing_items)
    - is_enough: Boolean
    - missing_items: Yetishmayotgan ingrediyentlar ro'yxati
    """
    missing_items = []

    if self.product_type == 'simple' and self.direct_ingredient:
        needed = quantity
        if self.direct_ingredient.quantity < needed:
            missing_items.append({
                'name': self.direct_ingredient.name,
                'available': self.direct_ingredient.quantity,
                'needed': needed,
                'unit': self.direct_ingredient.unit
            })
            return False, missing_items
        return True, []

    elif self.product_type == 'compound':
        for recipe in self.recipe_set.all():
            needed = recipe.quantity_needed * quantity
            if recipe.ingredient.quantity < needed - 0.001:  # Kichik xatolik chegarasi
                missing_items.append({
                    'name': recipe.ingredient.name,
                    'available': recipe.ingredient.quantity,
                    'needed': needed,
                    'unit': recipe.ingredient.unit
                })

        if missing_items:
            return False, missing_items
        return True, []

    return True, []



@cashier_or_admin_required
def new_sale(request):
    """Yangi buyurtma - kassirning asosiy sahifasi"""
    if request.method == 'POST':
        with transaction.atomic():
            sale = Sale.objects.create(total_amount=0)

            total_amount = Decimal('0')
            errors = []
            sale_items_data = []

            for key, value in request.POST.items():
                if key.startswith('product_') and value and int(value) > 0:
                    product_id = key.split('_')[1]
                    try:
                        product = Product.objects.get(id=product_id, is_active=True)
                        quantity = int(value)

                        # Omborda yetarlimi tekshirish (tuple qaytaradi)
                        check_result = product.check_stock(quantity)

                        # Eski versiya bilan moslik uchun
                        if isinstance(check_result, tuple):
                            is_enough, missing_items = check_result
                        else:
                            # Eski versiya (faqat boolean)
                            is_enough = check_result
                            missing_items = []

                        if not is_enough:
                            error_msg = f"❌ {product.name} ({quantity} dona) uchun yetarli emas:\n"
                            for item in missing_items:
                                error_msg += f"   • {item['name']}: kerak {item['needed']} {item['unit']}, bor {item['available']} {item['unit']}\n"
                            errors.append(error_msg)
                            continue

                        sale_items_data.append({
                            'product': product,
                            'quantity': quantity
                        })
                        total_amount += product.selling_price * quantity

                    except Product.DoesNotExist:
                        errors.append(f"⚠️ Mahsulot ID {product_id} topilmadi")

            if errors:
                sale.delete()
                for err in errors:
                    messages.error(request, err)
                return redirect('new_sale')

            for item_data in sale_items_data:
                SaleItem.objects.create(
                    sale=sale,
                    product=item_data['product'],
                    quantity=item_data['quantity']
                )

            sale.total_amount = total_amount
            sale.save()
            sale.reduce_inventory()

            messages.success(request, f"✅ Buyurtma qabul qilindi! Jami: {total_amount:,.0f} so‘m")
            return redirect('sale_receipt', sale_id=sale.id)

    # GET so'rovi - mahsulotlarni ko'rsatish
    products = Product.objects.filter(is_active=True)

    # Qidiruv
    search_query = request.GET.get('search', '')
    if search_query:
        products = products.filter(name__icontains=search_query)

    # Paginatsiya
    page = int(request.GET.get('page', 1))
    per_page = 20
    start = (page - 1) * per_page
    end = start + per_page
    total_pages = (products.count() + per_page - 1) // per_page
    products_page = products[start:end]

    # Har bir mahsulot uchun yetarlilik tekshiruvi
    for product in products_page:
        check_result = product.check_stock(1)
        if isinstance(check_result, tuple):
            product.stock_ok = check_result[0]
        else:
            product.stock_ok = check_result

    context = {
        'products': products_page,
        'total_products': products.count(),
        'search_query': search_query,
        'page': page,
        'total_pages': total_pages,
        'per_page': per_page,
        'start': start,
    }
    return render(request, 'cafe/new_sale.html', context)


@cashier_or_admin_required
def sale_receipt(request, sale_id):
    """Chekni ko'rish va qayta chop etish"""
    sale = get_object_or_404(Sale, id=sale_id)
    return render(request, 'cafe/receipt.html', {'sale': sale})


@admin_required
def reprint_receipt(request, sale_id):
    """Chekni qayta chop etish"""
    sale = get_object_or_404(Sale, id=sale_id)
    try:
        print_sale_receipt(sale)
        messages.success(request, "Chek qayta chop etildi!")
    except Exception as e:
        messages.error(request, f"Chek chop etishda xatolik: {e}")
    return redirect('sale_receipt', sale_id=sale_id)


@cashier_or_admin_required
def inventory_list(request):
    """Ombor holati ro'yxati"""
    ingredients = Ingredient.objects.all().order_by('name')
    total_inventory_value = sum(ing.total_value() for ing in ingredients)

    context = {
        'ingredients': ingredients,
        'total_inventory_value': total_inventory_value,
    }
    return render(request, 'cafe/inventory.html', context)


@admin_required
def update_inventory(request, ingredient_id):
    """Ombor mahsulotini yangilash (qo'shimcha kelganda)"""
    ingredient = get_object_or_404(Ingredient, id=ingredient_id)

    if request.method == 'POST':
        try:
            additional_qty = Decimal(request.POST.get('additional_qty', '0'))
            if additional_qty <= 0:
                messages.error(request, "Miqdor musbat bo'lishi kerak")
                return redirect('update_inventory', ingredient_id=ingredient_id)

            ingredient.quantity += additional_qty
            ingredient.save()
            messages.success(request,
                             f"{ingredient.name} omborga {additional_qty} {ingredient.unit} qo'shildi. Hozirgi miqdor: {ingredient.quantity} {ingredient.unit}")
        except:
            messages.error(request, "Noto'g'ri miqdor kiritildi")

        return redirect('inventory_list')

    return render(request, 'cafe/update_inventory.html', {'ingredient': ingredient})


@admin_required
def edit_ingredient(request, ingredient_id):
    """Ingredient narxini o'zgartirish"""
    ingredient = get_object_or_404(Ingredient, id=ingredient_id)

    if request.method == 'POST':
        try:
            new_price = Decimal(request.POST.get('price_per_unit', '0'))
            if new_price <= 0:
                messages.error(request, "Narx musbat bo'lishi kerak")
                return redirect('edit_ingredient', ingredient_id=ingredient_id)

            ingredient.price_per_unit = new_price
            ingredient.save()
            messages.success(request, f"{ingredient.name} narxi yangilandi: {new_price} so‘m/{ingredient.unit}")
        except:
            messages.error(request, "Noto'g'ri narx kiritildi")

        return redirect('inventory_list')

    return render(request, 'cafe/edit_ingredient.html', {'ingredient': ingredient})


@admin_required
def report_view(request):
    """Hisobotlar sahifasi - filtr bilan"""
    # Filtrlash parametrlari
    start_date_str = request.GET.get('start_date', '')
    end_date_str = request.GET.get('end_date', '')
    report_type = request.GET.get('report_type', 'daily')

    # Standart qiymatlar
    if not start_date_str:
        start_date = timezone.now().date() - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()

    if not end_date_str:
        end_date = timezone.now().date()
    else:
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()

    # Sotuvlarni filtrlash
    sales = Sale.objects.filter(date__date__range=[start_date, end_date])

    # Umumiy hisoblar
    total_revenue = sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_profit = sales.aggregate(Sum('profit'))['profit__sum'] or Decimal('0')
    total_cost = total_revenue - total_profit
    total_sales_count = sales.count()

    # Mahsulotlar bo'yicha statistika
    product_stats = {}
    ingredient_usage = {}

    for sale in sales:
        for item in sale.items.all():
            product_name = item.product.name
            if product_name not in product_stats:
                product_stats[product_name] = {
                    'quantity': 0,
                    'revenue': 0,
                    'profit': 0
                }
            product_stats[product_name]['quantity'] += item.quantity
            product_stats[product_name]['revenue'] += item.price_at_sale * item.quantity
            product_stats[product_name]['profit'] += item.profit

            # Ingrediyentlar sarfini hisoblash (tarkibli mahsulotlar uchun)
            if item.product.product_type == 'compound':
                for recipe in item.product.recipe_set.all():
                    ing_name = recipe.ingredient.name
                    used_qty = recipe.quantity_needed * item.quantity
                    if ing_name not in ingredient_usage:
                        ingredient_usage[ing_name] = {
                            'quantity': 0,
                            'unit': recipe.ingredient.unit
                        }
                    ingredient_usage[ing_name]['quantity'] += used_qty
            elif item.product.product_type == 'simple' and item.product.direct_ingredient:
                ing_name = item.product.direct_ingredient.name
                used_qty = item.quantity
                if ing_name not in ingredient_usage:
                    ingredient_usage[ing_name] = {
                        'quantity': 0,
                        'unit': item.product.direct_ingredient.unit
                    }
                ingredient_usage[ing_name]['quantity'] += used_qty

    # Kunlik hisobot (agar daily tanlangan bo'lsa)
    daily_data = []
    if report_type == 'daily':
        current_date = start_date
        while current_date <= end_date:
            day_sales = sales.filter(date__date=current_date)
            day_revenue = day_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
            day_profit = day_sales.aggregate(Sum('profit'))['profit__sum'] or Decimal('0')
            daily_data.append({
                'date': current_date,
                'revenue': day_revenue,
                'profit': day_profit,
                'count': day_sales.count()
            })
            current_date += timedelta(days=1)

    context = {
        'start_date': start_date,
        'end_date': end_date,
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'total_cost': total_cost,
        'total_sales_count': total_sales_count,
        'product_stats': product_stats,
        'ingredient_usage': ingredient_usage,
        'daily_data': daily_data,
        'report_type': report_type,
    }
    return render(request, 'cafe/reports.html', context)


@cashier_or_admin_required
def product_list(request):
    """Mahsulotlar ro'yxati va boshqaruvi"""
    products = Product.objects.all().prefetch_related('recipe_set__ingredient')

    # Har bir mahsulot uchun qo'shimcha ma'lumot
    for product in products:
        product.current_profit = product.profit_per_unit()
        product.margin = (product.current_profit / product.selling_price * 100) if product.selling_price > 0 else 0

    context = {
        'products': products,
    }
    return render(request, 'cafe/products.html', context)


@admin_required
def toggle_product_status(request, product_id):
    """Mahsulot faolligini o'zgartirish (aktiv/noaktiv)"""
    product = get_object_or_404(Product, id=product_id)
    product.is_active = not product.is_active
    product.save()
    status = "faollashtirildi" if product.is_active else "faolsizlantirildi"
    messages.success(request, f"{product.name} {status}")
    return redirect('product_list')


@admin_required
def sale_history(request):
    """Sotuvlar tarixi - faqat admin"""
    sales = Sale.objects.all().order_by('-date')

    # Filtrlash
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', '')

    if search_query and search_query.isdigit():
        sales = sales.filter(id=int(search_query))

    if status_filter:
        sales = sales.filter(status=status_filter)

    # Statistik ma'lumotlar
    active_count = Sale.objects.filter(status='active').count()
    cancelled_count = Sale.objects.filter(status='cancelled').count()
    total_count = sales.count()

    # Paginatsiya
    page = int(request.GET.get('page', 1))
    per_page = 20
    start = (page - 1) * per_page
    end = start + per_page
    total_pages = (sales.count() + per_page - 1) // per_page
    sales_page = sales[start:end]

    context = {
        'sales': sales_page,
        'page': page,
        'total_pages': total_pages,
        'search_query': search_query,
        'status_filter': status_filter,
        'active_count': active_count,
        'cancelled_count': cancelled_count,
        'total_count': total_count,
    }
    return render(request, 'cafe/sale_history.html', context)

@cashier_or_admin_required
def sale_detail(request, sale_id):
    """Sotuv detali"""
    sale = get_object_or_404(Sale, id=sale_id)

    for item in sale.items.all():
        item.total = item.price_at_sale * item.quantity
        # Debug uchun konsolga chiqaramiz
        print(f"Item: {item.product.name}, price: {item.price_at_sale}, qty: {item.quantity}, total: {item.total}")

    return render(request, 'cafe/sale_detail.html', {'sale': sale})




@admin_required
def expense_list(request):
    """Chiqimlar ro'yxati va boshqaruvi - faqat admin"""

    # Filtrlash
    start_date = request.GET.get('start_date', '')
    end_date = request.GET.get('end_date', '')
    search_query = request.GET.get('search', '')

    expenses = Expense.objects.all()

    if start_date:
        expenses = expenses.filter(date__gte=start_date)
    if end_date:
        expenses = expenses.filter(date__lte=end_date)
    if search_query:
        expenses = expenses.filter(comment__icontains=search_query)

    # Jami chiqimlar
    total_expenses = expenses.aggregate(Sum('amount'))['amount__sum'] or Decimal('0')

    # Paginatsiya
    page = int(request.GET.get('page', 1))
    per_page = 20
    start = (page - 1) * per_page
    end = start + per_page
    total_pages = (expenses.count() + per_page - 1) // per_page
    expenses_page = expenses[start:end]

    context = {
        'expenses': expenses_page,
        'total_expenses': total_expenses,
        'total_count': expenses.count(),
        'start_date': start_date,
        'end_date': end_date,
        'search_query': search_query,
        'page': page,
        'total_pages': total_pages,
    }
    return render(request, 'cafe/expense_list.html', context)


@admin_required
def expense_add(request):
    """Yangi chiqim qo'shish - faqat admin"""
    if request.method == 'POST':
        try:
            amount = Decimal(request.POST.get('amount', '0'))
            date = request.POST.get('date', timezone.now().date())
            comment = request.POST.get('comment', '')

            if amount <= 0:
                messages.error(request, "Summa musbat bo'lishi kerak!")
                return redirect('expense_add')

            Expense.objects.create(
                amount=amount,
                date=date,
                comment=comment,
                created_by=request.user
            )
            messages.success(request, f"✅ Chiqim qo'shildi: {amount:,.0f} so'm")
            return redirect('expense_list')

        except Exception as e:
            messages.error(request, f"Xatolik: {e}")
            return redirect('expense_add')

    return render(request, 'cafe/expense_add.html')


@admin_required
def expense_edit(request, expense_id):
    """Chiqimni tahrirlash - faqat admin"""
    expense = get_object_or_404(Expense, id=expense_id)

    if request.method == 'POST':
        try:
            expense.amount = Decimal(request.POST.get('amount', '0'))
            expense.date = request.POST.get('date', expense.date)
            expense.comment = request.POST.get('comment', '')
            expense.save()

            messages.success(request, f"✅ Chiqim tahrirlandi: {expense.amount:,.0f} so'm")
            return redirect('expense_list')

        except Exception as e:
            messages.error(request, f"Xatolik: {e}")
            return redirect('expense_edit', expense_id=expense_id)

    return render(request, 'cafe/expense_edit.html', {'expense': expense})


@admin_required
def expense_delete(request, expense_id):
    """Chiqimni o'chirish - faqat admin"""
    expense = get_object_or_404(Expense, id=expense_id)

    if request.method == 'POST':
        amount = expense.amount
        expense.delete()
        messages.success(request, f"✅ Chiqim o'chirildi: {amount:,.0f} so'm")
        return redirect('expense_list')

    return render(request, 'cafe/expense_delete.html', {'expense': expense})


from django.utils import timezone


@admin_required
def cancel_sale(request, sale_id):
    """Buyurtmani bekor qilish - faqat admin"""
    sale = get_object_or_404(Sale, id=sale_id)

    if sale.status == 'cancelled':
        messages.warning(request, f"⚠️ Sotuv #{sale.id} allaqachon bekor qilingan!")
        return redirect('sale_detail', sale_id=sale.id)

    if request.method == 'POST':
        # Omborni tiklash
        sale.restore_inventory()

        # Sotuvni bekor qilish
        sale.status = 'cancelled'
        sale.profit = Decimal('0')
        sale.cancelled_at = timezone.now()
        sale.cancelled_by = request.user
        sale.save()

        messages.success(request, f"✅ Sotuv #{sale.id} bekor qilindi! Ombor qayta tiklandi.")
        return redirect('sale_detail', sale_id=sale.id)

    # GET so'rovi - tasdiqlash sahifasi
    return render(request, 'cafe/cancel_sale.html', {'sale': sale})


from .utils import print_receipt


@cashier_or_admin_required
def sale_receipt(request, sale_id):
    """Chekni ko'rish va chop etish"""
    sale = get_object_or_404(Sale, id=sale_id)
    return render(request, 'cafe/receipt.html', {'sale': sale})


@cashier_or_admin_required
def print_receipt_view(request, sale_id):
    """Chekni printerga yuborish (AJAX yoki POST so'rovi bilan)"""
    sale = get_object_or_404(Sale, id=sale_id)

    if request.method == 'POST':
        success, message = print_receipt(sale)
        if success:
            messages.success(request, message)
        else:
            messages.warning(request, message)
        return redirect('sale_receipt', sale_id=sale.id)

    return redirect('sale_receipt', sale_id=sale.id)