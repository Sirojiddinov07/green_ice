from escpos.printer import Usb
from django.conf import settings
from decimal import Decimal


def generate_receipt_text(sale):
    """Chek matnini tayyorlash"""
    lines = []
    lines.append("=" * 32)
    lines.append(settings.CAFE_NAME.center(32))
    lines.append(settings.CAFE_ADDRESS.center(32))
    lines.append(f"Tel: {settings.CAFE_PHONE}".center(32))
    lines.append("=" * 32)
    lines.append("")
    lines.append(f"Sana: {sale.date.strftime('%d.%m.%Y %H:%M')}")
    lines.append(f"Sotuv №: {sale.id}")
    lines.append("")
    lines.append("-" * 32)
    lines.append(f"{'Mahsulot':<18} {'Son':>4} {'Narx':>8}")
    lines.append("-" * 32)

    for item in sale.items.all():
        name = item.product.name[:18]
        total = item.price_at_sale * item.quantity
        lines.append(f"{name:<18} {item.quantity:>4} {total:>8.0f}")

    lines.append("-" * 32)
    lines.append(f"{'JAMI':>22} {sale.total_amount:>8.0f}")

    if sale.profit > 0:
        lines.append(f"{'Foyda':>22} {sale.profit:>8.0f}")

    lines.append("")
    lines.append("=" * 32)
    lines.append("".center(32))
    lines.append("RAHMAT! XUSH KELIBSIZ!".center(32))
    lines.append("".center(32))
    lines.append("=" * 32)
    lines.append("\n\n\n")

    return "\n".join(lines)


def print_receipt(sale):
    """Chekni termal printerga yuborish"""
    try:
        # USB printerga ulanish (VID va PID ni o'z printeringizga moslang)
        # Xprinter XP-58II uchun standart VID/PID: 0x0fef, 0x811e
        printer = Usb(0x0fef, 0x811e)

        # Chek matnini tayyorlash
        text = generate_receipt_text(sale)

        # Printerga yuborish
        printer.text(text)

        # Qog'ozni kesish
        printer.cut()

        return True, "Chek chop etildi!"

    except Exception as e:
        # Agar printer topilmasa, faylga saqlash (test uchun)
        from django.conf import settings
        import os
        receipt_dir = os.path.join(settings.BASE_DIR, 'receipts')
        if not os.path.exists(receipt_dir):
            os.makedirs(receipt_dir)

        file_path = os.path.join(receipt_dir, f'receipt_{sale.id}.txt')
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(generate_receipt_text(sale))

        return False, f"Printer topilmadi! Chek faylga saqlandi: {file_path}"