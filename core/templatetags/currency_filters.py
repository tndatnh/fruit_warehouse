from django import template
from decimal import Decimal

register = template.Library()

@register.filter(name='vnd')
def vnd_currency(value):
    """
    Format số tiền sang định dạng chuẩn tiền tệ Việt Nam (VNĐ).
    Ví dụ:
      45000 -> 45.000 đ
      45000.00 -> 45.000 đ
      185000 -> 185.000 đ
    """
    if value is None or value == '':
        return '0 đ'
    try:
        if isinstance(value, str):
            value = value.strip().replace(',', '.')
        num = float(value)
        rounded = int(round(num))
        # Định dạng dấu chấm ngăn cách hàng nghìn theo chuẩn Việt Nam
        formatted = f"{rounded:,}".replace(',', '.')
        return f"{formatted} đ"
    except (ValueError, TypeError):
        return f"{value} đ"

@register.filter(name='vnd_num')
def vnd_number_only(value):
    """
    Chỉ định dạng số có dấu chấm ngăn cách hàng nghìn (không kèm chữ đ).
    Ví dụ: 45000.00 -> 45.000
    """
    if value is None or value == '':
        return '0'
    try:
        if isinstance(value, str):
            value = value.strip().replace(',', '.')
        num = float(value)
        rounded = int(round(num))
        return f"{rounded:,}".replace(',', '.')
    except (ValueError, TypeError):
        return str(value)
