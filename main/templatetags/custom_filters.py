from django import template

register = template.Library()

@register.filter
def multiply(value, arg):
    """Ikkita sonni ko'paytirish"""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

@register.filter
def get_item(dictionary, key):
    """Dictionary'dan key bo'yicha qiymat olish"""
    return dictionary.get(key)