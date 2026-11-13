"""
Tiện ích kết nối và bảo mật Cổng thanh toán điện tử VNPAY (Sandbox & Production)
Chuẩn HMAC-SHA512 theo quy chuẩn kỹ thuật VNPAY 2.1.0.
"""

import hmac
import hashlib
import urllib.parse
from datetime import datetime
from django.conf import settings


def create_vnpay_payment_url(order_code, amount, order_desc, ip_addr, return_url=None):
    """
    Tạo URL chuyển hướng thanh toán sang Cổng VNPAY.
    
    :param order_code: Mã đơn hàng (string/int)
    :param amount: Số tiền thanh toán (VNĐ)
    :param order_desc: Nội dung mô tả giao dịch (không dấu theo khuyến nghị VNPAY)
    :param ip_addr: Địa chỉ IP của khách hàng
    :param return_url: URL callback sau khi thanh toán xong
    :return: URL đầy đủ kèm chữ ký bảo mật vnp_SecureHash
    """
    vnpay_config = settings.VNPAY
    tmn_code = vnpay_config['TMN_CODE']
    hash_secret = vnpay_config['HASH_SECRET']
    url = vnpay_config['URL']
    callback_url = return_url or vnpay_config.get('RETURN_URL')

    vnp_request = {
        'vnp_Version': '2.1.0',
        'vnp_Command': 'pay',
        'vnp_TmnCode': tmn_code,
        'vnp_Amount': str(int(amount * 100)),  # VNPAY quy định đơn vị nhân 100
        'vnp_CurrCode': 'VND',
        'vnp_TxnRef': str(order_code),
        'vnp_OrderInfo': order_desc,
        'vnp_OrderType': 'other',
        'vnp_ReturnUrl': callback_url,
        'vnp_IpAddr': ip_addr,
        'vnp_CreateDate': datetime.now().strftime('%Y%m%d%H%M%S'),
        'vnp_Locale': 'vn',
    }

    # Sắp xếp tham số theo alphabet
    sorted_data = sorted(vnp_request.items())
    # Encode bằng quote_plus (khoảng trắng biến thành dấu +)
    query_string = '&'.join([f"{k}={urllib.parse.quote_plus(str(v))}" for k, v in sorted_data])

    # Tạo chữ ký điện tử HMAC-SHA512
    signature = hmac.new(
        hash_secret.encode('utf-8'),
        query_string.encode('utf-8'),
        hashlib.sha512
    ).hexdigest().upper()

    payment_url = f"{url}?{query_string}&vnp_SecureHash={signature}"
    return payment_url


def verify_vnpay_response(query_params, hash_secret=None):
    """
    Xác minh tính toàn vẹn và chữ ký điện tử từ VNPAY trả về (Return URL hoặc IPN).
    
    :param query_params: dict các query params nhận từ request.GET
    :param hash_secret: Secret key (nếu None sẽ lấy từ settings.VNPAY)
    :return: (is_valid: bool, computed_hash: str, received_hash: str)
    """
    if not hash_secret:
        hash_secret = settings.VNPAY['HASH_SECRET']

    params = {k: v for k, v in query_params.items()}

    # Lấy và loại bỏ chữ ký khỏi danh sách tính hash
    received_hash = params.pop('vnp_SecureHash', '') or ''
    params.pop('vnp_SecureHashType', None)
    received_hash = received_hash.upper()

    # Chỉ giữ các tham số bắt đầu bằng vnp_ và có giá trị
    vnp_params = {k: v for k, v in params.items() if k.startswith('vnp_') and v != ''}

    # Sắp xếp theo key
    sorted_params = sorted(vnp_params.items())
    query_string = '&'.join([f"{k}={urllib.parse.quote_plus(str(v))}" for k, v in sorted_params])

    # Tính chữ ký kiểm tra
    computed_hash = hmac.new(
        hash_secret.encode('utf-8'),
        query_string.encode('utf-8'),
        hashlib.sha512
    ).hexdigest().upper()

    is_valid = (computed_hash == received_hash)
    return is_valid, computed_hash, received_hash
