"""
Mobile REST API cho ứng dụng Flutter Native (FruitFresh Mobile).
Sử dụng TimestampSigner của Django để cấp & xác thực Bearer Token không cần cài thêm thư viện ngoài.
"""

import json
from functools import wraps
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .models import (
    Batch, Fruit, StorageZone, Sensor, SensorData,
    Threshold, AlertLog, ActivityLog
)

TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 ngày


def _get_signer():
    return TimestampSigner(salt='fruitfresh-mobile-api')


def _get_user_role(user):
    if not user or not user.is_authenticated:
        return 'guest'
    if user.is_superuser:
        return 'admin'
    profile = getattr(user, 'profile', None)
    return profile.role if profile else 'customer'


def _has_role(user, allowed_roles):
    return _get_user_role(user) in allowed_roles


def mobile_token_required(allowed_roles=None):
    """Decorator xác thực Bearer Token cho Flutter Mobile App."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            auth_header = request.headers.get('Authorization', '')
            if not auth_header.startswith('Bearer '):
                return JsonResponse({'success': False, 'message': 'Thiếu Bearer Token.'}, status=401)
            token = auth_header.split(' ', 1)[1].strip()
            try:
                user_id = _get_signer().unsign(token, max_age=TOKEN_MAX_AGE_SECONDS)
                user = User.objects.select_related('profile').filter(id=int(user_id), is_active=True).first()
                if not user:
                    return JsonResponse({'success': False, 'message': 'Tài khoản không tồn tại hoặc đã khóa.'}, status=401)
            except SignatureExpired:
                return JsonResponse({'success': False, 'message': 'Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.'}, status=401)
            except (BadSignature, ValueError):
                return JsonResponse({'success': False, 'message': 'Token không hợp lệ.'}, status=401)

            if allowed_roles and not _has_role(user, allowed_roles):
                return JsonResponse({'success': False, 'message': 'Tài khoản không có quyền thực hiện chức năng này.'}, status=403)

            request.mobile_user = user
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def _parse_json_body(request):
    try:
        return json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        return request.POST


@csrf_exempt
def mobile_login(request):
    """POST /api/mobile/login/ — Đăng nhập bằng username/email & password, trả Bearer Token."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Chỉ hỗ trợ POST.'}, status=405)

    body = _parse_json_body(request)
    login_input = (body.get('username') or '').strip()
    password = body.get('password') or ''

    if not login_input or not password:
        return JsonResponse({'success': False, 'message': 'Vui lòng nhập tài khoản và mật khẩu.'}, status=400)

    username = login_input
    if '@' in login_input:
        u_obj = User.objects.filter(email__iexact=login_input).first()
        if u_obj:
            username = u_obj.username

    user = authenticate(request, username=username, password=password)
    if not user:
        return JsonResponse({'success': False, 'message': 'Sai tên đăng nhập hoặc mật khẩu.'}, status=401)

    role = _get_user_role(user)
    profile = getattr(user, 'profile', None)
    full_name = profile.full_name if profile and profile.full_name else (user.get_full_name() or user.username)
    role_display = profile.get_role_display() if profile else ('Quản trị viên' if user.is_superuser else 'Khách hàng')

    token = _get_signer().sign(str(user.id))
    return JsonResponse({
        'success': True,
        'token': token,
        'user': {
            'id': user.id,
            'username': user.username,
            'full_name': full_name,
            'role': role,
            'role_display': role_display,
        }
    })


def _serialize_batch(batch):
    today = timezone.now().date()
    days_left = (batch.expiry_date - today).days if batch.expiry_date else None
    return {
        'id': batch.id,
        'batch_code': batch.batch_code,
        'qr_code': batch.qr_code,
        'fruit_id': batch.fruit.id,
        'fruit_name': batch.fruit.name,
        'unit': batch.fruit.unit,
        'zone_id': batch.storage_zone.id if batch.storage_zone else None,
        'zone_name': batch.storage_zone.name if batch.storage_zone else 'Chưa gán buồng',
        'initial_quantity': batch.initial_quantity,
        'current_quantity': batch.current_quantity,
        'supplier': batch.supplier or 'Không rõ',
        'expiry_date': batch.expiry_date.strftime('%d/%m/%Y') if batch.expiry_date else '',
        'raw_expiry_date': batch.expiry_date.isoformat() if batch.expiry_date else '',
        'days_left': days_left,
        'status': batch.status,
        'status_display': batch.get_status_display(),
    }


@mobile_token_required(['warehouse', 'sales', 'iot_tech', 'admin'])
def mobile_batches(request):
    """GET /api/mobile/batches/ — Danh sách lô hàng (sắp xếp FEFO) và danh sách buồng kho."""
    status_filter = request.GET.get('status', '').strip()
    qs = Batch.objects.select_related('fruit', 'storage_zone').order_by('expiry_date')
    if status_filter:
        qs = qs.filter(status=status_filter)

    batches = [_serialize_batch(b) for b in qs[:100]]
    zones = [
        {
            'id': z.id,
            'name': z.name,
            'zone_type': z.get_zone_type_display(),
            'target_temperature': float(z.target_temperature),
            'target_humidity': float(z.target_humidity),
        }
        for z in StorageZone.objects.all()
    ]
    return JsonResponse({'success': True, 'batches': batches, 'zones': zones})


@mobile_token_required(['warehouse', 'sales', 'iot_tech', 'admin'])
def mobile_batch_info(request):
    """GET /api/mobile/batch-info/?code=... — Tra cứu lô hàng theo mã QR."""
    code = request.GET.get('code', '').strip()
    if not code:
        return JsonResponse({'success': False, 'message': 'Thiếu mã QR hoặc mã lô.'}, status=400)

    batch = Batch.objects.select_related('fruit', 'storage_zone').filter(
        Q(batch_code__iexact=code) | Q(qr_code__iexact=code)
    ).first()
    if not batch:
        return JsonResponse({'success': False, 'message': f'Không tìm thấy lô hàng "{code}".'}, status=404)

    zones = [{'id': z.id, 'name': z.name} for z in StorageZone.objects.all()]
    data = _serialize_batch(batch)
    return JsonResponse({'success': True, 'batch': data, 'zones': zones})


@mobile_token_required(['warehouse', 'admin'])
def mobile_check_fefo(request):
    """GET /api/mobile/check-fefo/?batch_id=... — Kiểm tra quy tắc FEFO."""
    batch_id = request.GET.get('batch_id')
    if not batch_id:
        return JsonResponse({'success': False, 'message': 'Thiếu batch_id.'}, status=400)

    batch = Batch.objects.select_related('fruit').filter(id=batch_id).first()
    if not batch:
        return JsonResponse({'success': False, 'message': 'Không tìm thấy lô hàng.'}, status=404)

    earlier_batches = Batch.objects.filter(
        fruit=batch.fruit,
        status='in_stock',
        current_quantity__gt=0,
        expiry_date__lt=batch.expiry_date
    ).exclude(id=batch.id).select_related('storage_zone').order_by('expiry_date')

    earlier_list = [
        {
            'id': b.id,
            'batch_code': b.batch_code,
            'expiry_date': b.expiry_date.strftime('%d/%m/%Y'),
            'current_quantity': b.current_quantity,
            'unit': b.fruit.unit,
            'zone_name': b.storage_zone.name if b.storage_zone else 'Chưa gán buồng',
        }
        for b in earlier_batches
    ]

    if earlier_list:
        return JsonResponse({
            'success': True,
            'is_violation': True,
            'message': f"Cảnh báo FEFO: Có {len(earlier_list)} lô {batch.fruit.name} hết hạn sớm hơn cần xuất trước!",
            'earlier_batches': earlier_list,
        })

    return JsonResponse({
        'success': True,
        'is_violation': False,
        'message': 'Hợp lệ chuẩn FEFO! Đây là lô có hạn dùng cận nhất trong kho.',
        'earlier_batches': [],
    })


@csrf_exempt
@mobile_token_required(['warehouse', 'admin'])
def mobile_confirm_inbound(request):
    """POST /api/mobile/confirm-inbound/ — Xác nhận nhập kho & gán buồng lạnh."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Chỉ hỗ trợ POST.'}, status=405)

    body = _parse_json_body(request)
    batch_id = body.get('batch_id')
    zone_id = body.get('zone_id')
    quantity = body.get('quantity')

    if not batch_id or not zone_id:
        return JsonResponse({'success': False, 'message': 'Vui lòng chọn lô hàng và buồng bảo quản.'}, status=400)

    try:
        with transaction.atomic():
            batch = Batch.objects.select_for_update().select_related('fruit').filter(id=batch_id).first()
            zone = StorageZone.objects.filter(id=zone_id).first()
            if not batch or not zone:
                return JsonResponse({'success': False, 'message': 'Lô hàng hoặc buồng kho không tồn tại.'}, status=404)

            if quantity is not None:
                qty = int(quantity)
                if qty <= 0:
                    return JsonResponse({'success': False, 'message': 'Số lượng nhập phải lớn hơn 0.'}, status=400)
                batch.initial_quantity = qty
                batch.current_quantity = qty

            batch.storage_zone = zone
            batch.status = 'in_stock'
            batch.import_date = timezone.now()
            batch.save()

            fruit = batch.fruit
            fruit.stock = sum(b.current_quantity for b in Batch.objects.filter(fruit=fruit, status='in_stock'))
            fruit.save()

            ActivityLog.objects.create(
                user=request.mobile_user,
                action="inbound_qr_mobile",
                target_table="Batch",
                target_id=batch.id,
                description=f"[App Mobile] {request.mobile_user.username} nhập lô {batch.batch_code} ({batch.current_quantity} {fruit.unit}) vào {zone.name}",
                ip_address=request.META.get('REMOTE_ADDR')
            )

        return JsonResponse({
            'success': True,
            'message': f"Đã nhập lô {batch.batch_code} vào {zone.name} thành công!",
            'batch': _serialize_batch(batch),
        })
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'Lỗi xử lý: {str(e)}'}, status=500)


@csrf_exempt
@mobile_token_required(['warehouse', 'admin'])
def mobile_confirm_outbound(request):
    """POST /api/mobile/confirm-outbound/ — Xác nhận xuất kho FEFO hoặc xuất hủy."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Chỉ hỗ trợ POST.'}, status=405)

    body = _parse_json_body(request)
    batch_id = body.get('batch_id')
    quantity = body.get('quantity')
    reason = body.get('reason', 'Xuất bán thường')

    if not batch_id or not quantity:
        return JsonResponse({'success': False, 'message': 'Thiếu ID lô hàng hoặc số lượng xuất.'}, status=400)

    try:
        qty = int(quantity)
        if qty <= 0:
            return JsonResponse({'success': False, 'message': 'Số lượng xuất phải lớn hơn 0.'}, status=400)

        with transaction.atomic():
            batch = Batch.objects.select_for_update().select_related('fruit', 'storage_zone').filter(id=batch_id).first()
            if not batch:
                return JsonResponse({'success': False, 'message': 'Không tìm thấy lô hàng.'}, status=404)

            if batch.status != 'in_stock':
                return JsonResponse({'success': False, 'message': f'Lô hàng đang ở trạng thái "{batch.get_status_display()}", không thể xuất.'}, status=400)

            if qty > batch.current_quantity:
                return JsonResponse({'success': False, 'message': f'Số lượng xuất ({qty}) vượt quá tồn kho lô ({batch.current_quantity}).'}, status=400)

            batch.current_quantity -= qty
            if batch.current_quantity == 0:
                batch.status = 'disposed' if 'hủy' in reason.lower() else 'exported'
            batch.save()

            fruit = batch.fruit
            fruit.stock = sum(b.current_quantity for b in Batch.objects.filter(fruit=fruit, status='in_stock'))
            fruit.save()

            ActivityLog.objects.create(
                user=request.mobile_user,
                action="outbound_qr_mobile",
                target_table="Batch",
                target_id=batch.id,
                description=f"[App Mobile] {request.mobile_user.username} xuất {qty} {fruit.unit} từ {batch.batch_code} ({reason}). Còn lại: {batch.current_quantity}",
                ip_address=request.META.get('REMOTE_ADDR')
            )

        return JsonResponse({
            'success': True,
            'message': f"Đã xuất {qty} {fruit.unit} từ lô {batch.batch_code}!",
            'batch': _serialize_batch(batch),
        })
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'Lỗi xử lý: {str(e)}'}, status=500)


@mobile_token_required(['warehouse', 'iot_tech', 'sales', 'admin'])
def mobile_iot_status(request):
    """GET /api/mobile/iot-status/ — Trạng thái nhiệt độ/độ ẩm các buồng kho và cảnh báo gần nhất."""
    zones_data = []
    for z in StorageZone.objects.prefetch_related('sensors', 'threshold').all():
        sensor = z.sensors.filter(status='online').first() or z.sensors.first()
        threshold = getattr(z, 'threshold', None)
        latest = SensorData.objects.filter(sensor=sensor).order_by('-recorded_at').first() if sensor else None

        cur_temp = float(latest.temperature) if latest else None
        cur_hum = float(latest.humidity) if latest else None
        is_alert = False
        alert_reason = ''

        if latest and threshold:
            if cur_temp > float(threshold.max_temperature):
                is_alert = True
                alert_reason = f"Quá nhiệt ({cur_temp}°C > {threshold.max_temperature}°C)"
            elif cur_temp < float(threshold.min_temperature):
                is_alert = True
                alert_reason = f"Dưới nhiệt ({cur_temp}°C < {threshold.min_temperature}°C)"
            elif cur_hum > float(threshold.max_humidity):
                is_alert = True
                alert_reason = f"Quá ẩm ({cur_hum}% > {threshold.max_humidity}%)"
            elif cur_hum < float(threshold.min_humidity):
                is_alert = True
                alert_reason = f"Quá khô ({cur_hum}% < {threshold.min_humidity}%)"

        zones_data.append({
            'id': z.id,
            'name': z.name,
            'zone_type': z.get_zone_type_display(),
            'sensor_code': sensor.sensor_code if sensor else 'N/A',
            'sensor_status': sensor.status if sensor else 'offline',
            'temperature': cur_temp,
            'humidity': cur_hum,
            'target_temperature': float(z.target_temperature),
            'target_humidity': float(z.target_humidity),
            'min_temperature': float(threshold.min_temperature) if threshold else None,
            'max_temperature': float(threshold.max_temperature) if threshold else None,
            'recorded_at': latest.recorded_at.strftime('%H:%M:%S %d/%m') if latest else 'Chưa có dữ liệu',
            'is_alert': is_alert,
            'alert_reason': alert_reason,
        })

    recent_alerts = [
        {
            'zone_name': a.storage_zone.name,
            'alert_type': a.get_alert_type_display(),
            'temperature': float(a.temperature),
            'humidity': float(a.humidity),
            'telegram_sent': a.telegram_sent,
            'created_at': a.created_at.strftime('%H:%M %d/%m'),
        }
        for a in AlertLog.objects.select_related('storage_zone').order_by('-created_at')[:8]
    ]

    return JsonResponse({
        'success': True,
        'zones': zones_data,
        'recent_alerts': recent_alerts,
    })
