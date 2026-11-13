"""
Context Processors for Core App
Cung cấp số lượng giỏ hàng và tổng tiền toàn cục cho tất cả templates.
"""

from .models import CartItem


def cart_processor(request):
    """Tính tổng số lượng mặt hàng và tổng tiền trong giỏ hàng."""
    cart_count = 0
    cart_total = 0

    if request.user.is_authenticated:
        cart_items = CartItem.objects.filter(user=request.user).select_related('fruit')
        for item in cart_items:
            cart_count += item.quantity
            cart_total += item.quantity * item.fruit.price
    else:
        cart = request.session.get('cart', {})
        for item in cart.values():
            qty = item.get('quantity', 1)
            price = float(item.get('price', 0))
            cart_count += qty
            cart_total += qty * price

    return {
        'cart_count': cart_count,
        'cart_total': cart_total,
    }
