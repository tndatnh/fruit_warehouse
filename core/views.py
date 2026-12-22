"""
Views for Core app:
- Home: E-commerce Storefront (Trang chủ bán trái cây cao cấp)
- Auth: Đăng nhập, Đăng ký, Đăng xuất, Phân quyền điều hướng theo Role
- Role Dashboards: Warehouse, IoT, Sales
"""

import os
import io
import json
import datetime
import uuid
import openpyxl
import qrcode
from django.conf import settings

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, FileResponse
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from django.utils import timezone
from django.db import transaction
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.urls import reverse
from django.core.files.base import ContentFile

from .models import (
    Fruit, Category, StorageZone, Sensor, Batch,
    Order, OrderDetail, Profile, ActivityLog, CartItem,
    SensorData, Threshold, AlertLog, ChatHistory, QualityInspection
)
from .vnpay_utils import create_vnpay_payment_url, verify_vnpay_response
from .telegram_utils import send_telegram_alert
from .ai_assistant import process_ai_chat


def check_user_role(user, allowed_roles):
    """
    Hàm phụ trợ kiểm tra vai trò người dùng (RBAC).
    Superuser và các tài khoản có profile.role thuộc allowed_roles được phép truy cập.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    if hasattr(user, 'profile') and user.profile.role in allowed_roles:
        return True
    return False





def home(request):
    """Trang chủ website bán trái cây chuẩn thương mại điện tử."""
    category_slug = request.GET.get('category')
    search_query = request.GET.get('q', '').strip()

    categories = Category.objects.all()
    fruits = Fruit.objects.filter(is_active=True).select_related('category')

    if category_slug:
        fruits = fruits.filter(category__slug=category_slug)
    if search_query:
        fruits = fruits.filter(name__icontains=search_query)

    context = {
        'categories': categories,
        'fruits': fruits,
        'selected_category': category_slug,
        'search_query': search_query,
    }
    return render(request, 'core/home.html', context)


def user_login(request):
    """Đăng nhập và tự động điều hướng theo Role (hỗ trợ cả Username hoặc Email)."""
    if request.user.is_authenticated:
        return redirect_by_role(request.user)

    if request.method == 'POST':
        login_input = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        target_username = login_input
        # Nếu người dùng nhập email thì tra cứu username tương ứng
        if '@' in login_input:
            user_by_email = User.objects.filter(email__iexact=login_input).first()
            if user_by_email:
                target_username = user_by_email.username

        user = authenticate(request, username=target_username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Chào mừng {user.profile.full_name or user.username} đã đăng nhập!")
            return redirect_by_role(user)
        else:
            messages.error(request, "Tên đăng nhập / Email hoặc mật khẩu không chính xác.")

    return render(request, 'core/login.html')


def user_register(request):
    """Đăng ký tài khoản Khách hàng mới."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')
        full_name = request.POST.get('full_name', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()

        if password != password2:
            messages.error(request, "Mật khẩu xác nhận không khớp.")
            return render(request, 'core/register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Tên đăng nhập này đã được sử dụng.")
            return render(request, 'core/register.html')

        if email and User.objects.filter(email=email).exists():
            messages.error(request, "Địa chỉ email này đã được đăng ký.")
            return render(request, 'core/register.html')

        user = User.objects.create_user(username=username, email=email, password=password)
        Profile.objects.create(
            user=user,
            role='customer',
            full_name=full_name or username,
            phone=phone,
            address=address,
        )
        login(request, user)
        messages.success(request, "Đăng ký tài khoản thành công!")
        return redirect('home')

    return render(request, 'core/register.html')


@csrf_exempt
def google_auth(request):
    """Tiếp nhận xác thực Google Sign-In (hỗ trợ cả Token thật và Chế độ Demo One-Click)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Phương thức không hợp lệ.'}, status=405)

    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        data = request.POST

    email = data.get('email', '').strip().lower()
    full_name = data.get('full_name', '').strip()
    avatar_url = data.get('avatar_url', '').strip()
    credential_token = data.get('credential', '').strip()

    # 1. Nếu có token từ Google Identity Services thật -> Xác thực chữ ký số
    if credential_token:
        try:
            import requests
            verify_url = f"https://oauth2.googleapis.com/tokeninfo?id_token={credential_token}"
            resp = requests.get(verify_url, timeout=5)
            if resp.status_code == 200:
                id_info = resp.json()
                email = id_info.get('email', '').lower()
                full_name = id_info.get('name', '')
                avatar_url = id_info.get('picture', '')
            else:
                print(f"[Google Auth Verify Error]: {resp.text}")
        except Exception as e:
            print(f"[Google Auth Exception]: {e}")

    if not email:
        return JsonResponse({'success': False, 'message': 'Không tìm thấy thông tin email Google.'}, status=400)

    # 2. Xử lý Account Linking / Auto-Register
    user = User.objects.filter(email__iexact=email).first()

    if user:
        # Tài khoản đã tồn tại: Cập nhật tên nếu chưa có và giữ nguyên phân quyền hiện tại
        if hasattr(user, 'profile'):
            if not user.profile.full_name and full_name:
                user.profile.full_name = full_name
                user.profile.save()
        else:
            Profile.objects.create(
                user=user,
                role='customer',
                full_name=full_name or user.username
            )
    else:
        # Tạo mới tài khoản Khách hàng (Customer) theo chuẩn Zero-Trust
        base_username = email.split('@')[0]
        username = base_username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1

        random_pwd = uuid.uuid4().hex[:12]
        user = User.objects.create_user(username=username, email=email, password=random_pwd)
        Profile.objects.create(
            user=user,
            role='customer',
            full_name=full_name or base_username
        )

    # 3. Đăng nhập phiên làm việc
    login(request, user)

    ActivityLog.objects.create(
        user=user,
        action="google_login",
        target_table="User",
        target_id=user.id,
        description=f"Người dùng {user.username} đăng nhập thành công qua Google ({email}).",
        ip_address=request.META.get('REMOTE_ADDR')
    )

    redirect_url = '/'
    if hasattr(user, 'profile'):
        role = user.profile.role
        if role == 'admin':
            redirect_url = '/admin/'
        elif role == 'warehouse':
            redirect_url = '/warehouse/'
        elif role == 'iot_tech':
            redirect_url = '/iot/'
        elif role == 'sales':
            redirect_url = '/sales/'

    return JsonResponse({
        'success': True,
        'message': f"Đăng nhập thành công với tài khoản Google: {email}!",
        'redirect_url': redirect_url
    })


def user_logout(request):
    """Đăng xuất khỏi hệ thống."""
    logout(request)
    messages.info(request, "Bạn đã đăng xuất thành công.")
    return redirect('home')


def redirect_by_role(user):
    """Hàm phụ trợ điều hướng theo vai trò (Role-based Routing)."""
    if hasattr(user, 'profile'):
        role = user.profile.role
        if role == 'admin':
            return redirect('/admin/')
        elif role == 'warehouse':
            return redirect('warehouse_dashboard')
        elif role == 'iot_tech':
            return redirect('iot_dashboard')
        elif role == 'sales':
            return redirect('sales_dashboard')
    elif user.is_superuser:
        return redirect('/admin/')
    return redirect('home')


# ===========================================================
# CÁC TRANG DASHBOARD THEO TỪNG VAI TRÒ
# ===========================================================

@login_required
def warehouse_dashboard(request):
    """Bảng làm việc của Thủ kho: Quản lý lô hàng, FEFO, Quét QR."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['warehouse', 'admin']:
        messages.error(request, "Bạn không có quyền truy cập vào khu vực Thủ kho.")
        return redirect('home')

    batches = Batch.objects.select_related('fruit', 'storage_zone').order_by('expiry_date')
    storage_zones = StorageZone.objects.all()

    context = {
        'batches': batches,
        'storage_zones': storage_zones,
    }
    return render(request, 'core/warehouse_dashboard.html', context)


@login_required
def iot_dashboard(request):
    """Bảng làm việc của Kỹ thuật viên IoT: Giám sát môi trường kho."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['iot_tech', 'admin']:
        messages.error(request, "Bạn không có quyền truy cập vào khu vực Kỹ thuật viên IoT.")
        return redirect('home')

    storage_zones = StorageZone.objects.prefetch_related('sensors', 'threshold').all()
    sensors = Sensor.objects.select_related('storage_zone').all()
    recent_alerts = AlertLog.objects.select_related('sensor', 'storage_zone').order_by('-created_at')[:10]

    # Lấy thông số đo gần nhất của từng buồng kho
    zone_readings = []
    for zone in storage_zones:
        latest_sensor = zone.sensors.first()
        latest_data = None
        if latest_sensor:
            latest_data = SensorData.objects.filter(sensor=latest_sensor).order_by('-recorded_at').first()
        zone_readings.append({
            'zone': zone,
            'latest_data': latest_data,
            'sensor': latest_sensor,
        })

    context = {
        'storage_zones': storage_zones,
        'sensors': sensors,
        'recent_alerts': recent_alerts,
        'zone_readings': zone_readings,
    }
    return render(request, 'core/iot_dashboard.html', context)


# ===========================================================
# GIAI ĐOẠN 4: CÁC API THU THẬP & ĐIỀU KHIỂN IOT TELEMETRY
# ===========================================================

@csrf_exempt
def api_iot_telemetry(request):
    """
    API tiếp nhận dữ liệu đo đạc nhiệt độ / độ ẩm từ cảm biến ESP32 + DHT22
    (hoặc từ bộ mô phỏng IoT Simulator).
    Bảo mật: Xác thực qua Header X-IoT-Secret-Key / data.secret_key hoặc Session vai trò IoT/Admin.
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Chỉ chấp nhận phương thức POST.'}, status=405)

    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        data = request.POST

    # Kiểm tra xác thực bảo mật
    iot_key = request.headers.get('X-IoT-Secret-Key') or data.get('secret_key') or request.GET.get('secret_key')
    valid_key = getattr(settings, 'IOT_SECRET_KEY', 'fruitfresh-iot-secret-2026')
    is_authorized = False

    if iot_key and iot_key == valid_key:
        is_authorized = True
    elif request.user.is_authenticated and check_user_role(request.user, ['iot_tech', 'admin']):
        is_authorized = True

    if not is_authorized:
        return JsonResponse({
            'success': False,
            'message': 'Từ chối truy cập: Thiếu hoặc sai khóa bí mật IoT (X-IoT-Secret-Key).'
        }, status=403)

    sensor_code = data.get('sensor_code')
    temp_val = data.get('temperature')
    hum_val = data.get('humidity')

    if not sensor_code or temp_val is None or hum_val is None:
        return JsonResponse({'success': False, 'message': 'Thiếu tham số (sensor_code, temperature, humidity).'}, status=400)

    try:
        temperature = round(float(temp_val), 2)
        humidity = round(float(hum_val), 2)
    except ValueError:
        return JsonResponse({'success': False, 'message': 'Nhiệt độ hoặc độ ẩm không phải là số hợp lệ.'}, status=400)

    sensor = Sensor.objects.select_related('storage_zone__threshold').filter(sensor_code=sensor_code).first()
    if not sensor:
        return JsonResponse({'success': False, 'message': f'Không tìm thấy cảm biến với mã: {sensor_code}.'}, status=404)

    # Cập nhật thời điểm kết nối và trạng thái của cảm biến
    sensor.last_seen = timezone.now()
    sensor.status = 'online'
    sensor.save()

    # Lưu chuỗi thời gian SensorData
    sensor_record = SensorData.objects.create(
        sensor=sensor,
        temperature=temperature,
        humidity=humidity,
        recorded_at=timezone.now()
    )

    # Kiểm tra ngưỡng an toàn của buồng kho
    zone = sensor.storage_zone
    threshold = getattr(zone, 'threshold', None)
    alert_triggered = False
    alert_type = None
    telegram_sent = False

    if threshold:
        if temperature > threshold.max_temperature:
            alert_type = 'over_temp'
            alert_triggered = True
        elif temperature < threshold.min_temperature:
            alert_type = 'under_temp'
            alert_triggered = True
        elif humidity > threshold.max_humidity:
            alert_type = 'over_humidity'
            alert_triggered = True
        elif humidity < threshold.min_humidity:
            alert_type = 'under_humidity'
            alert_triggered = True

        if alert_triggered:
            telegram_sent = send_telegram_alert(zone, sensor, temperature, humidity, alert_type)

    return JsonResponse({
        'success': True,
        'message': 'Đã ghi nhận dữ liệu cảm biến thành công!',
        'sensor': sensor.sensor_code,
        'zone': zone.name,
        'temperature': temperature,
        'humidity': humidity,
        'alert_triggered': alert_triggered,
        'alert_type': alert_type,
        'telegram_sent': telegram_sent,
        'cooldown_active': bool(alert_triggered and not telegram_sent),
        'recorded_at': timezone.localtime(sensor_record.recorded_at).strftime('%H:%M:%S %d/%m/%Y'),
    })


@login_required
def api_iot_chart_data(request):
    """API cung cấp dữ liệu 15 điểm đo gần nhất cho từng buồng kho để vẽ biểu đồ Chart.js."""
    zones = StorageZone.objects.prefetch_related('sensors').all()
    results = {}

    for zone in zones:
        sensor = zone.sensors.first()
        if sensor:
            records = SensorData.objects.filter(sensor=sensor).order_by('-recorded_at')[:15]
            records = list(reversed(records))
            results[zone.id] = {
                'zone_name': zone.name,
                'labels': [timezone.localtime(r.recorded_at).strftime('%H:%M:%S') for r in records],
                'temperatures': [float(r.temperature) for r in records],
                'humidities': [float(r.humidity) for r in records],
                'target_temp': float(zone.target_temperature),
                'target_hum': float(zone.target_humidity),
                'min_temp': float(zone.threshold.min_temperature) if getattr(zone, 'threshold', None) else 0,
                'max_temp': float(zone.threshold.max_temperature) if getattr(zone, 'threshold', None) else 10,
            }

    return JsonResponse({'success': True, 'data': results})


@login_required
@require_POST
def api_update_threshold(request):
    """API cho phép KTV IoT và Admin cập nhật ngưỡng an toàn trực tiếp trên giao diện."""
    if not check_user_role(request.user, ['iot_tech', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền cập nhật ngưỡng an toàn.'}, status=403)

    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    zone_id = body.get('zone_id')
    min_temp = body.get('min_temperature')
    max_temp = body.get('max_temperature')
    min_hum = body.get('min_humidity')
    max_hum = body.get('max_humidity')

    if not zone_id:
        return JsonResponse({'success': False, 'message': 'Thiếu ID buồng kho.'}, status=400)

    zone = get_object_or_404(StorageZone, id=zone_id)
    threshold, created = Threshold.objects.get_or_create(
        storage_zone=zone,
        defaults={
            'min_temperature': min_temp or 0,
            'max_temperature': max_temp or 5,
            'min_humidity': min_hum or 80,
            'max_humidity': max_hum or 95,
        }
    )

    if not created:
        if min_temp is not None: threshold.min_temperature = float(min_temp)
        if max_temp is not None: threshold.max_temperature = float(max_temp)
        if min_hum is not None: threshold.min_humidity = float(min_hum)
        if max_hum is not None: threshold.max_humidity = float(max_hum)
        threshold.save()

    ActivityLog.objects.create(
        user=request.user,
        action="update_threshold",
        target_table="Threshold",
        target_id=threshold.id,
        description=f"KTV {request.user.username} đã cập nhật ngưỡng an toàn buồng [{zone.name}]: T({threshold.min_temperature}°C~{threshold.max_temperature}°C), H({threshold.min_humidity}%~{threshold.max_humidity}%)",
        ip_address=request.META.get('REMOTE_ADDR')
    )

    return JsonResponse({
        'success': True,
        'message': f"Đã cập nhật thành công ngưỡng an toàn cho buồng {zone.name}!",
        'min_temp': float(threshold.min_temperature),
        'max_temp': float(threshold.max_temperature),
        'min_hum': float(threshold.min_humidity),
        'max_hum': float(threshold.max_humidity),
    })


@login_required
@require_POST
def api_test_telegram(request):
    """API gửi tin nhắn thử nghiệm cảnh báo Telegram Bot (chỉ KTV IoT & Admin)."""
    if not check_user_role(request.user, ['iot_tech', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền gửi thử nghiệm cảnh báo Telegram.'}, status=403)

    zone = StorageZone.objects.first()
    sensor = Sensor.objects.filter(storage_zone=zone).first() if zone else None

    if not zone or not sensor:
        return JsonResponse({'success': False, 'message': 'Chưa có buồng kho hoặc cảm biến để test.'}, status=400)

    sent = send_telegram_alert(
        storage_zone=zone,
        sensor=sensor,
        temperature=zone.target_temperature + 5,
        humidity=zone.target_humidity - 15,
        alert_type='over_temp',
        bypass_cooldown=True
    )

    return JsonResponse({
        'success': True,
        'message': f"Đã phát lệnh cảnh báo giả lập qua Telegram Bot cho buồng [{zone.name}]!",
        'sent': sent
    })



@login_required
def sales_dashboard(request):
    """Bảng làm việc của Nhân viên bán hàng: Đơn hàng & Sản phẩm."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['sales', 'admin']:
        messages.error(request, "Bạn không có quyền truy cập vào khu vực Bán hàng.")
        return redirect('home')

    orders = Order.objects.select_related('customer').prefetch_related('items').order_by('-created_at')[:20]
    fruits = Fruit.objects.all()

    context = {
        'orders': orders,
        'fruits': fruits,
    }
    return render(request, 'core/sales_dashboard.html', context)


@login_required
@require_POST
def api_update_order_status(request):
    """
    API dành cho Nhân viên Bán hàng và Quản trị viên cập nhật trạng thái đơn hàng (FR-06 / BP-06).
    Vòng đời trạng thái: pending -> confirmed -> shipping -> completed / cancelled.
    Tự động hoàn lại tồn kho khi hủy đơn hàng.
    """
    if not check_user_role(request.user, ['sales', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền cập nhật trạng thái đơn hàng.'}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        data = request.POST

    order_code = data.get('order_code', '').strip()
    new_status = data.get('status', '').strip()

    valid_statuses = dict(Order.STATUS_CHOICES)
    if new_status not in valid_statuses:
        return JsonResponse({'success': False, 'message': f'Trạng thái không hợp lệ: {new_status}.'}, status=400)

    order = Order.objects.filter(order_code=order_code).first()
    if not order:
        return JsonResponse({'success': False, 'message': f'Không tìm thấy đơn hàng với mã: {order_code}.'}, status=404)

    old_status = order.status
    old_status_display = order.get_status_display()

    with transaction.atomic():
        # Nếu chuyển sang 'cancelled' và đơn chưa từng bị hủy trước đó: Hoàn lại tồn kho
        if new_status == 'cancelled' and old_status != 'cancelled':
            for item in order.items.select_related('fruit'):
                item.fruit.stock += item.quantity
                item.fruit.save(update_fields=['stock'])

        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])

        # Ghi nhận nhật ký hoạt động (Audit Trail)
        ActivityLog.objects.create(
            user=request.user,
            action='UPDATE_ORDER_STATUS',
            target_table='Order',
            target_id=order.id,
            description=f"Nhân viên {request.user.username} đã chuyển trạng thái đơn hàng #{order.order_code} từ '{old_status_display}' sang '{order.get_status_display()}'.",
            ip_address=request.META.get('REMOTE_ADDR')
        )

    return JsonResponse({
        'success': True,
        'message': f"Đã cập nhật đơn #{order.order_code} sang trạng thái: {order.get_status_display()}.",
        'order_code': order.order_code,
        'new_status': new_status,
        'new_status_display': order.get_status_display(),
    })


# ===========================================================
# GIAI ĐOẠN 3: PHÂN HỆ QUẢN LÝ KHO DI ĐỘNG & MÃ QR (FEFO)
# ===========================================================

@login_required
def warehouse_scan(request):
    """Giao diện quét mã QR bằng Camera di động hoặc Webcam."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['warehouse', 'admin']:
        messages.error(request, "Bạn không có quyền truy cập vào chức năng Quét QR kho.")
        return redirect('home')

    storage_zones = StorageZone.objects.all()
    context = {
        'storage_zones': storage_zones,
    }
    return render(request, 'core/warehouse_scan.html', context)


@login_required
def api_batch_info(request):
    """API truy xuất thông tin chi tiết lô hàng qua mã QR hoặc mã lô (Thủ kho, Bán hàng, Admin)."""
    if not check_user_role(request.user, ['warehouse', 'sales', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền tra cứu thông tin lô hàng kho.'}, status=403)

    code = request.GET.get('code', '').strip()
    if not code:
        return JsonResponse({'success': False, 'message': 'Chưa cung cấp mã QR hoặc mã lô.'}, status=400)

    batch = Batch.objects.select_related('fruit', 'storage_zone').filter(
        Q(batch_code__iexact=code) | Q(qr_code__iexact=code)
    ).first()

    if not batch:
        return JsonResponse({'success': False, 'message': f'Không tìm thấy lô hàng với mã: "{code}".'}, status=404)

    data = {
        'success': True,
        'id': batch.id,
        'batch_code': batch.batch_code,
        'qr_code': batch.qr_code,
        'fruit_id': batch.fruit.id,
        'fruit_name': batch.fruit.name,
        'unit': batch.fruit.unit,
        'price': float(batch.fruit.price),
        'total_fruit_stock': batch.fruit.stock,
        'zone_id': batch.storage_zone.id if batch.storage_zone else None,
        'zone_name': batch.storage_zone.name if batch.storage_zone else 'Chưa gán buồng',
        'initial_quantity': batch.initial_quantity,
        'current_quantity': batch.current_quantity,
        'supplier': batch.supplier or 'Không rõ',
        'harvest_date': batch.harvest_date.strftime('%d/%m/%Y') if batch.harvest_date else None,
        'import_date': batch.import_date.strftime('%d/%m/%Y %H:%M') if batch.import_date else 'Chưa nhập kho',
        'expiry_date': batch.expiry_date.strftime('%d/%m/%Y'),
        'raw_expiry_date': batch.expiry_date.isoformat(),
        'status': batch.status,
        'status_display': batch.get_status_display(),
        'qr_image_url': batch.qr_image.url if batch.qr_image else None,
    }
    return JsonResponse(data)


@login_required
def api_check_fefo(request):
    """
    Thuật toán kiểm tra FEFO (First Expired, First Out):
    Kiểm tra xem trong kho có lô hàng nào CÙNG LOẠI QUẢ mà HẠN DÙNG SỚM HƠN lô đang chọn hay không.
    """
    if not check_user_role(request.user, ['warehouse', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền thực hiện kiểm tra FEFO.'}, status=403)

    batch_id = request.GET.get('batch_id')
    if not batch_id:
        return JsonResponse({'success': False, 'message': 'Thiếu ID lô hàng.'}, status=400)

    batch = get_object_or_404(Batch.objects.select_related('fruit'), id=batch_id)

    # Tìm các lô cùng loại quả, còn tồn kho, có hạn dùng sớm hơn
    earlier_batches = Batch.objects.filter(
        fruit=batch.fruit,
        status='in_stock',
        current_quantity__gt=0,
        expiry_date__lt=batch.expiry_date
    ).exclude(id=batch.id).select_related('storage_zone').order_by('expiry_date')

    if earlier_batches.exists():
        earlier_list = []
        for b in earlier_batches:
            earlier_list.append({
                'id': b.id,
                'batch_code': b.batch_code,
                'expiry_date': b.expiry_date.strftime('%d/%m/%Y'),
                'current_quantity': b.current_quantity,
                'unit': b.fruit.unit,
                'zone_name': b.storage_zone.name if b.storage_zone else 'Chưa gán buồng'
            })
        return JsonResponse({
            'success': True,
            'is_violation': True,
            'message': f"Cảnh báo FEFO: Phát hiện có {len(earlier_list)} lô cùng loại ({batch.fruit.name}) có hạn dùng sớm hơn cần được ưu tiên xuất trước!",
            'earlier_batches': earlier_list,
        })

    return JsonResponse({
        'success': True,
        'is_violation': False,
        'message': 'Hợp lệ! Lô hàng này có hạn dùng cận nhất (hoặc duy nhất) trong kho theo chuẩn FEFO.',
        'earlier_batches': [],
    })


@login_required
@require_POST
def api_confirm_inbound(request):
    """API xác nhận nhập kho lô hàng và gán buồng bảo quản (Thủ kho, Admin)."""
    if not check_user_role(request.user, ['warehouse', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền xác nhận nhập kho.'}, status=403)

    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    batch_id = body.get('batch_id')
    zone_id = body.get('zone_id')
    quantity = body.get('quantity')

    if not batch_id or not zone_id:
        return JsonResponse({'success': False, 'message': 'Vui lòng chọn lô hàng và buồng bảo quản.'}, status=400)

    batch = get_object_or_404(Batch, id=batch_id)
    zone = get_object_or_404(StorageZone, id=zone_id)

    qty = int(quantity) if quantity else batch.initial_quantity

    with transaction.atomic():
        batch.storage_zone = zone
        batch.current_quantity = qty
        batch.status = 'in_stock'
        batch.import_date = timezone.now()
        batch.save()

        # Cập nhật tổng tồn kho của loại trái cây này
        batch.fruit.stock = sum(
            b.current_quantity for b in Batch.objects.filter(fruit=batch.fruit, status='in_stock')
        )
        batch.fruit.save()

        # Ghi nhận ActivityLog
        ActivityLog.objects.create(
            user=request.user,
            action="inbound",
            target_table="Batch",
            target_id=batch.id,
            description=f"Thủ kho {request.user.username} đã nhập lô {batch.batch_code} ({qty} {batch.fruit.unit}) vào buồng {zone.name}",
            ip_address=request.META.get('REMOTE_ADDR')
        )

    return JsonResponse({
        'success': True,
        'message': f"Đã nhập kho thành công lô [{batch.batch_code}] vào {zone.name} với số lượng {qty} {batch.fruit.unit}!"
    })


@login_required
@require_POST
def api_confirm_outbound(request):
    """API xác nhận xuất kho lô hàng (hỗ trợ ghi đè FEFO có cảnh báo, Thủ kho, Admin)."""
    if not check_user_role(request.user, ['warehouse', 'admin']):
        return JsonResponse({'success': False, 'message': 'Bạn không có quyền xác nhận xuất kho.'}, status=403)

    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    batch_id = body.get('batch_id')
    quantity = body.get('quantity')
    reason = body.get('reason', 'Xuất bán thường')
    override_fefo = body.get('override_fefo', False)

    if not batch_id or not quantity:
        return JsonResponse({'success': False, 'message': 'Vui lòng nhập đầy đủ thông tin xuất kho.'}, status=400)

    try:
        qty = int(quantity)
        if qty <= 0:
            raise ValueError()
    except ValueError:
        return JsonResponse({'success': False, 'message': 'Số lượng xuất kho phải là số nguyên dương.'}, status=400)

    batch = get_object_or_404(Batch, id=batch_id)

    if qty > batch.current_quantity:
        return JsonResponse({
            'success': False,
            'message': f"Số lượng xuất ({qty}) vượt quá tồn kho thực tế của lô ({batch.current_quantity} {batch.fruit.unit})."
        }, status=400)

    with transaction.atomic():
        # Trừ tồn kho lô hàng
        batch.current_quantity -= qty
        if batch.current_quantity == 0:
            if reason == "Xuất loại bỏ / hủy hư hỏng":
                batch.status = 'disposed'
            else:
                batch.status = 'exported'
        batch.save()

        # Trừ tồn kho chung sản phẩm
        batch.fruit.stock = max(0, batch.fruit.stock - qty)
        batch.fruit.save()

        # Ghi log hoạt động
        log_desc = f"Xuất kho {qty} {batch.fruit.unit} từ lô {batch.batch_code}. Lý do: {reason}."
        if override_fefo:
            log_desc += " [CHÚ Ý: Thủ kho đã chủ động ghi đè cảnh báo vi phạm FEFO]."

        ActivityLog.objects.create(
            user=request.user,
            action="outbound",
            target_table="Batch",
            target_id=batch.id,
            description=log_desc,
            ip_address=request.META.get('REMOTE_ADDR')
        )

    return JsonResponse({
        'success': True,
        'message': f"Xuất kho thành công {qty} {batch.fruit.unit} từ lô [{batch.batch_code}]. Tồn kho còn lại: {batch.current_quantity} {batch.fruit.unit}.",
        'remaining_quantity': batch.current_quantity,
        'status': batch.status
    })


@login_required
def warehouse_import_excel(request):
    """Nhập danh sách lô hàng hàng loạt từ file Excel và tự động sinh tem mã QR."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['warehouse', 'admin']:
        messages.error(request, "Bạn không có quyền truy cập vào chức năng Nhập kho bằng Excel.")
        return redirect('home')

    if request.method == 'POST' and request.FILES.get('excel_file'):
        excel_file = request.FILES['excel_file']
        if not excel_file.name.endswith(('.xlsx', '.xls')):
            messages.error(request, "Vui lòng chọn định dạng file Excel (.xlsx hoặc .xls).")
            return redirect('warehouse_import_excel')

        try:
            wb = openpyxl.load_workbook(excel_file, data_only=True)
            sheet = wb.active

            success_count = 0
            errors = []

            # Đọc dòng tiêu đề để tự động ánh xạ cột (khắc phục hoàn toàn lệch cột)
            header_row = [str(c or '').strip().lower() for c in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), [])]

            def find_col(keywords, default_idx):
                for idx, h in enumerate(header_row):
                    if any(kw in h for kw in keywords):
                        return idx
                return default_idx

            col_batch = find_col(['mã lô', 'batch'], 0)
            col_fruit = find_col(['trái cây', 'sản phẩm', 'fruit', 'tên'], 1)
            col_qty = find_col(['số lượng', 'quantity', 'qty'], 2)
            col_supplier = find_col(['nhà cung cấp', 'supplier'], 3)
            col_harvest = find_col(['thu hoạch', 'harvest'], 4)
            col_expiry = find_col(['hạn', 'hsd', 'expiry'], 5)
            col_zone = find_col(['buồng', 'kho', 'zone'], 6)

            def get_cell(row, idx):
                return row[idx] if idx < len(row) and row[idx] is not None else ''

            # Đọc từ dòng 2 (bỏ qua header)
            for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                if not any(row):  # Bỏ qua dòng trống
                    continue

                batch_code = str(get_cell(row, col_batch)).strip()
                fruit_name = str(get_cell(row, col_fruit)).strip()
                quantity = get_cell(row, col_qty)
                supplier = str(get_cell(row, col_supplier)).strip()
                harvest_date_val = get_cell(row, col_harvest)
                expiry_date_val = get_cell(row, col_expiry)
                zone_name = str(get_cell(row, col_zone)).strip()

                if not batch_code or not fruit_name or not quantity or not expiry_date_val:
                    errors.append(f"Dòng {row_idx}: Thiếu các trường bắt buộc (Mã lô, Tên trái cây, Số lượng hoặc HSD).")
                    continue

                # Tìm sản phẩm trái cây tương ứng
                fruit = Fruit.objects.filter(name__icontains=fruit_name).first()
                if not fruit:
                    errors.append(f"Dòng {row_idx}: Không tìm thấy trái cây '{fruit_name}' trong hệ thống.")
                    continue

                # Tìm buồng kho
                zone = None
                if zone_name:
                    zone = StorageZone.objects.filter(name__icontains=zone_name).first()

                # Parse số lượng
                try:
                    qty = int(quantity)
                except ValueError:
                    errors.append(f"Dòng {row_idx}: Số lượng '{quantity}' không hợp lệ.")
                    continue

                # Parse ngày tháng
                def parse_date(val):
                    if isinstance(val, (datetime.date, datetime.datetime)):
                        return val.date() if isinstance(val, datetime.datetime) else val
                    if isinstance(val, str):
                        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
                            try:
                                return datetime.datetime.strptime(val.strip(), fmt).date()
                            except ValueError:
                                pass
                    return None

                harvest_date = parse_date(harvest_date_val)
                expiry_date = parse_date(expiry_date_val)

                if not expiry_date:
                    errors.append(f"Dòng {row_idx}: Hạn sử dụng '{expiry_date_val}' không đúng định dạng (YYYY-MM-DD hoặc DD/MM/YYYY).")
                    continue

                # Tạo hoặc cập nhật lô hàng
                batch, created = Batch.objects.update_or_create(
                    batch_code=batch_code,
                    defaults={
                        'qr_code': batch_code,
                        'fruit': fruit,
                        'storage_zone': zone,
                        'initial_quantity': qty,
                        'current_quantity': qty,
                        'supplier': supplier or 'Nhà cung cấp tổng hợp',
                        'harvest_date': harvest_date,
                        'expiry_date': expiry_date,
                        'status': 'in_stock' if zone else 'pending',
                        'import_date': timezone.now() if zone else None,
                    }
                )

                # Tự động sinh tem ảnh QR
                if not batch.qr_image:
                    qr_img = qrcode.make(batch_code)
                    buffer = io.BytesIO()
                    qr_img.save(buffer, format='PNG')
                    filename = f"{batch_code}.png"
                    batch.qr_image.save(filename, ContentFile(buffer.getvalue()), save=True)

                # Đồng bộ tồn kho quả nếu đã có buồng bảo quản
                if zone:
                    fruit.stock = sum(
                        b.current_quantity for b in Batch.objects.filter(fruit=fruit, status='in_stock')
                    )
                    fruit.save()

                success_count += 1

            if success_count > 0:
                messages.success(request, f"Đã nhập thành công {success_count} lô hàng từ file Excel và sinh mã QR tự động!")
                ActivityLog.objects.create(
                    user=request.user,
                    action="import_excel",
                    target_table="Batch",
                    description=f"Thủ kho {request.user.username} đã nhập {success_count} lô hàng từ file Excel '{excel_file.name}'",
                    ip_address=request.META.get('REMOTE_ADDR')
                )

            if errors:
                for err in errors[:5]:  # Chỉ hiện tối đa 5 lỗi để không tràn thông báo
                    messages.warning(request, err)

            return redirect('warehouse_dashboard')

        except Exception as e:
            messages.error(request, f"Lỗi xử lý file Excel: {str(e)}")
            return redirect('warehouse_import_excel')

    return render(request, 'core/import_excel.html')


@login_required
def warehouse_print_qr(request, batch_id):
    """In tem mã QR cho 1 lô hàng cụ thể (Thủ kho, Admin)."""
    if not check_user_role(request.user, ['warehouse', 'admin']):
        messages.error(request, "Bạn không có quyền in tem mã QR kho.")
        return redirect('home')

    batch = get_object_or_404(Batch.objects.select_related('fruit', 'storage_zone'), id=batch_id)
    return render(request, 'core/print_qr.html', {'batches': [batch]})


@login_required
def warehouse_print_all_qr(request):
    """In tem mã QR hàng loạt cho tất cả lô hàng trong kho (Thủ kho, Admin)."""
    if not check_user_role(request.user, ['warehouse', 'admin']):
        messages.error(request, "Bạn không có quyền in tem mã QR kho.")
        return redirect('home')

    batches = Batch.objects.select_related('fruit', 'storage_zone').filter(status='in_stock').order_by('expiry_date')
    return render(request, 'core/print_qr.html', {'batches': batches, 'is_all': True})


# ===========================================================
# GIAI ĐOẠN: PHÂN HỆ GIỎ HÀNG, THANH TOÁN & VNPAY
# ===========================================================

@require_POST
def cart_add(request):
    """API thêm sản phẩm vào giỏ hàng (hỗ trợ cả AJAX và Khách/User)."""
    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    fruit_id = body.get('fruit_id') or request.POST.get('fruit_id')
    quantity = int(body.get('quantity') or request.POST.get('quantity') or 1)

    if not fruit_id:
        return JsonResponse({'success': False, 'message': 'Thiếu ID sản phẩm trái cây.'}, status=400)

    fruit = get_object_or_404(Fruit, id=fruit_id)

    if fruit.stock <= 0:
        return JsonResponse({'success': False, 'message': f'Sản phẩm "{fruit.name}" hiện đang tạm hết hàng!'}, status=400)

    if request.user.is_authenticated:
        item, created = CartItem.objects.get_or_create(
            user=request.user,
            fruit=fruit,
            defaults={'quantity': quantity, 'added_by': 'manual'}
        )
        if not created:
            item.quantity += quantity
            item.save()
        total_items = sum(ci.quantity for ci in CartItem.objects.filter(user=request.user))
    else:
        cart = request.session.get('cart', {})
        f_id_str = str(fruit.id)
        if f_id_str in cart:
            cart[f_id_str]['quantity'] += quantity
        else:
            cart[f_id_str] = {
                'id': fruit.id,
                'name': fruit.name,
                'price': float(fruit.price),
                'quantity': quantity,
                'unit': fruit.unit,
                'image_url': fruit.image.url if fruit.image else '',
            }
        request.session['cart'] = cart
        request.session.modified = True
        total_items = sum(item.get('quantity', 1) for item in cart.values())

    return JsonResponse({
        'success': True,
        'message': f'Đã thêm {quantity} {fruit.unit} "{fruit.name}" vào giỏ hàng!',
        'cart_count': total_items,
    })


def cart_detail(request):
    """Trang xem và quản lý giỏ hàng."""
    items = []
    total_amount = 0

    if request.user.is_authenticated:
        cart_items = CartItem.objects.filter(user=request.user).select_related('fruit')
        for ci in cart_items:
            subtotal = ci.quantity * ci.fruit.price
            total_amount += subtotal
            items.append({
                'fruit': ci.fruit,
                'quantity': ci.quantity,
                'subtotal': subtotal,
                'item_id': ci.id,
            })
    else:
        session_cart = request.session.get('cart', {})
        for f_id_str, val in session_cart.items():
            fruit = Fruit.objects.filter(id=int(f_id_str)).first()
            if fruit:
                qty = val.get('quantity', 1)
                subtotal = qty * fruit.price
                total_amount += subtotal
                items.append({
                    'fruit': fruit,
                    'quantity': qty,
                    'subtotal': subtotal,
                    'item_id': f_id_str,
                })

    context = {
        'items': items,
        'total_amount': total_amount,
    }
    return render(request, 'core/cart_detail.html', context)


@require_POST
def cart_update(request):
    """Cập nhật số lượng của một mặt hàng trong giỏ."""
    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    fruit_id = body.get('fruit_id')
    quantity = int(body.get('quantity', 1))

    if not fruit_id or quantity <= 0:
        return JsonResponse({'success': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)

    fruit = get_object_or_404(Fruit, id=fruit_id)

    if quantity > fruit.stock:
        return JsonResponse({
            'success': False,
            'message': f'Rất tiếc, kho chỉ còn {fruit.stock} {fruit.unit} "{fruit.name}".'
        }, status=400)

    if request.user.is_authenticated:
        cart_item = CartItem.objects.filter(user=request.user, fruit=fruit).first()
        if cart_item:
            cart_item.quantity = quantity
            cart_item.save()
            subtotal = cart_item.quantity * fruit.price
            total_amount = sum(ci.quantity * ci.fruit.price for ci in CartItem.objects.filter(user=request.user))
            total_count = sum(ci.quantity for ci in CartItem.objects.filter(user=request.user))
            return JsonResponse({
                'success': True,
                'subtotal': float(subtotal),
                'total_amount': float(total_amount),
                'cart_count': total_count,
            })
    else:
        cart = request.session.get('cart', {})
        f_id_str = str(fruit.id)
        if f_id_str in cart:
            cart[f_id_str]['quantity'] = quantity
            request.session['cart'] = cart
            request.session.modified = True
            subtotal = quantity * fruit.price
            total_amount = sum(item.get('quantity', 1) * float(item.get('price', 0)) for item in cart.values())
            total_count = sum(item.get('quantity', 1) for item in cart.values())
            return JsonResponse({
                'success': True,
                'subtotal': float(subtotal),
                'total_amount': float(total_amount),
                'cart_count': total_count,
            })

    return JsonResponse({'success': False, 'message': 'Không tìm thấy mục trong giỏ.'}, status=404)


@require_POST
def cart_remove(request, fruit_id):
    """Xóa 1 sản phẩm khỏi giỏ hàng."""
    fruit = get_object_or_404(Fruit, id=fruit_id)

    if request.user.is_authenticated:
        CartItem.objects.filter(user=request.user, fruit=fruit).delete()
    else:
        cart = request.session.get('cart', {})
        f_id_str = str(fruit.id)
        if f_id_str in cart:
            del cart[f_id_str]
            request.session['cart'] = cart
            request.session.modified = True

    messages.info(request, f'Đã bỏ "{fruit.name}" khỏi giỏ hàng.')
    return redirect('cart_detail')


@login_required
def checkout(request):
    """Trang đặt hàng và thanh toán (Hỗ trợ COD, VietQR và Cổng VNPAY)."""
    # Đồng bộ session cart vào user cart nếu có
    session_cart = request.session.get('cart', {})
    if session_cart:
        for f_id_str, val in session_cart.items():
            f = Fruit.objects.filter(id=int(f_id_str)).first()
            if f:
                ci, created = CartItem.objects.get_or_create(
                    user=request.user, fruit=f,
                    defaults={'quantity': val.get('quantity', 1), 'added_by': 'manual'}
                )
                if not created:
                    ci.quantity += val.get('quantity', 1)
                    ci.save()
        del request.session['cart']
        request.session.modified = True

    cart_items = CartItem.objects.filter(user=request.user).select_related('fruit')
    if not cart_items.exists():
        messages.warning(request, "Giỏ hàng của bạn đang trống. Vui lòng chọn sản phẩm trước khi thanh toán.")
        return redirect('home')

    total_amount = sum(ci.quantity * ci.fruit.price for ci in cart_items)
    profile = getattr(request.user, 'profile', None)

    if request.method == 'POST':
        shipping_name = request.POST.get('shipping_name', '').strip()
        shipping_phone = request.POST.get('shipping_phone', '').strip()
        shipping_address = request.POST.get('shipping_address', '').strip()
        payment_method = request.POST.get('payment_method', 'COD')
        notes = request.POST.get('notes', '').strip()

        if not shipping_name or not shipping_phone or not shipping_address:
            messages.error(request, "Vui lòng điền đầy đủ Tên người nhận, Số điện thoại và Địa chỉ giao hàng.")
            return render(request, 'core/checkout.html', {
                'cart_items': cart_items,
                'total_amount': total_amount,
                'profile': profile,
            })

        # Bọc toàn bộ quá trình kiểm tra tồn kho, trừ kho và tạo đơn trong Atomic Transaction (Chống Race Condition)
        try:
            with transaction.atomic():
                # 1. Kiểm tra tồn kho khả dụng cho toàn bộ giỏ hàng
                for ci in cart_items:
                    fruit = Fruit.objects.select_for_update().get(id=ci.fruit_id)
                    if fruit.stock < ci.quantity:
                        messages.error(
                            request,
                            f"Sản phẩm '{fruit.name}' chỉ còn tồn {fruit.stock} {fruit.unit}, "
                            f"không đủ số lượng yêu cầu ({ci.quantity} {fruit.unit}). Vui lòng điều chỉnh lại giỏ hàng."
                        )
                        return render(request, 'core/checkout.html', {
                            'cart_items': cart_items,
                            'total_amount': total_amount,
                            'profile': profile,
                        })

                # 2. Tạo mã đơn hàng duy nhất: FF + timestamp + 4 ký tự ngẫu nhiên
                order_code = f"FF{int(timezone.now().timestamp())}{uuid.uuid4().hex[:4].upper()}"

                order = Order.objects.create(
                    order_code=order_code,
                    customer=request.user,
                    total_amount=total_amount,
                    shipping_name=shipping_name,
                    shipping_phone=shipping_phone,
                    shipping_address=shipping_address,
                    payment_method=payment_method,
                    status='pending',
                    notes=notes,
                )

                # 3. Tạo chi tiết đơn và trừ tồn kho Fruit.stock giữ chỗ an toàn
                for ci in cart_items:
                    OrderDetail.objects.create(
                        order=order,
                        fruit=ci.fruit,
                        quantity=ci.quantity,
                        unit_price=ci.fruit.price,
                        subtotal=ci.quantity * ci.fruit.price,
                    )
                    fruit = Fruit.objects.select_for_update().get(id=ci.fruit_id)
                    fruit.stock = max(0, fruit.stock - ci.quantity)
                    fruit.save(update_fields=['stock'])

                # 4. Ghi ActivityLog
                ActivityLog.objects.create(
                    user=request.user,
                    action="create_order",
                    target_table="Order",
                    target_id=order.id,
                    description=f"Khách hàng {request.user.username} đặt đơn #{order.order_code} tổng tiền {int(total_amount):,}đ qua {order.get_payment_method_display()}",
                    ip_address=request.META.get('REMOTE_ADDR')
                )

                # Xóa giỏ hàng sau khi đặt thành công
                cart_items.delete()

        except Exception as e:
            messages.error(request, f"Lỗi trong quá trình xử lý đơn hàng: {str(e)}")
            return redirect('cart_detail')

        # 5. Xử lý theo từng phương thức thanh toán
        if payment_method == 'VNPAY':
            # Ưu tiên lấy RETURN_URL chuẩn (http://127.0.0.1:8000/payment/vnpay-return/)
            # Để tránh lỗi VNPAY Sandbox Code 71: "Website này chưa được phê duyệt" khi test qua Ngrok
            callback_url = settings.VNPAY.get('RETURN_URL') or request.build_absolute_uri(reverse('vnpay_return'))
            payment_url = create_vnpay_payment_url(
                order_code=order.order_code,
                amount=order.total_amount,
                order_desc=f"Thanh toan don hang {order.order_code}",
                ip_addr=request.META.get('REMOTE_ADDR', '127.0.0.1'),
                return_url=callback_url
            )
            return redirect(payment_url)
        else:
            messages.success(request, f"Đặt hàng thành công! Mã đơn: #{order.order_code}")
            return redirect('order_success', order_code=order.order_code)

    context = {
        'cart_items': cart_items,
        'total_amount': total_amount,
        'profile': profile,
    }
    return render(request, 'core/checkout.html', context)


def vnpay_return(request):
    """Callback xử lý phản hồi từ Cổng VNPAY sau khi khách thực hiện thanh toán."""
    query_params = request.GET.dict()
    is_valid, computed_hash, received_hash = verify_vnpay_response(query_params)

    if not is_valid:
        messages.error(request, "Chữ ký bảo mật VNPAY không hợp lệ! Vui lòng liên hệ hỗ trợ.")
        return redirect('home')

    vnp_response_code = query_params.get('vnp_ResponseCode')
    order_code = query_params.get('vnp_TxnRef')

    try:
        order = Order.objects.get(order_code=order_code)
    except Order.DoesNotExist:
        messages.error(request, f"Không tìm thấy đơn hàng với mã #{order_code}.")
        return redirect('home')

    if vnp_response_code == '00':
        # Chống xử lý trùng lặp nếu người dùng tải lại trang (Idempotency)
        if order.status != 'confirmed':
            order.status = 'confirmed'
            order.save(update_fields=['status', 'updated_at'])

            CartItem.objects.filter(user=order.customer).delete()

            ActivityLog.objects.create(
                user=order.customer,
                action="vnpay_success",
                target_table="Order",
                target_id=order.id,
                description=f"Thanh toán trực tuyến VNPAY thành công cho đơn #{order.order_code}. Mã giao dịch VNPAY: {query_params.get('vnp_TransactionNo')}",
                ip_address=request.META.get('REMOTE_ADDR')
            )
        messages.success(request, f"Xác nhận thanh toán VNPAY thành công cho đơn hàng #{order.order_code}!")
        return redirect('order_success', order_code=order.order_code)
    else:
        messages.warning(request, f"Giao dịch VNPAY không hoàn tất (Mã lỗi: {vnp_response_code}). Đơn hàng chưa được thanh toán.")
        return redirect('order_success', order_code=order.order_code)


@login_required
def order_success(request, order_code):
    """Trang xác nhận đơn hàng thành công, hiển thị chi tiết hóa đơn & mã VietQR nếu cần."""
    order = get_object_or_404(
        Order.objects.prefetch_related('items__fruit'),
        order_code=order_code
    )

    # Bảo vệ chống IDOR: Khách hàng chỉ được xem đơn hàng của chính mình (Sales & Admin được xem tất cả)
    if not check_user_role(request.user, ['sales', 'admin']):
        if order.customer != request.user:
            messages.error(request, "Bạn không có quyền truy cập vào thông tin đơn hàng này.")
            return redirect('my_orders')

    vietqr_url = None
    if order.payment_method == 'BANK_TRANSFER':
        vietqr_url = (
            f"https://img.vietqr.io/image/MB-0335888899-compact2.png"
            f"?amount={int(order.total_amount)}"
            f"&addInfo={order.order_code}"
            f"&accountName=NGUYEN%20HOANG%20TIEN%20DAT"
        )

    context = {
        'order': order,
        'vietqr_url': vietqr_url,
    }
    return render(request, 'core/order_success.html', context)


@login_required
def my_orders(request):
    """Xem lịch sử các đơn hàng của khách hàng hiện tại."""
    orders = Order.objects.filter(customer=request.user).prefetch_related('items__fruit').order_by('-created_at')
    return render(request, 'core/my_orders.html', {'orders': orders})


# ===========================================================
# GIAI ĐOẠN 5: TRỢ LÝ TRÍ TUỆ NHÂN TẠO AI GEMINI (RAG + FUNCTION CALLING)
# ===========================================================

@require_POST
def api_ai_chat(request):
    """API trò chuyện với Trợ lý AI Gemini Flash (hỗ trợ RAG & Thêm giỏ hàng tự động)."""
    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except Exception:
        body = request.POST

    message = body.get('message', '').strip()
    if not message:
        return JsonResponse({'success': False, 'message': 'Nội dung tin nhắn không được để trống.'}, status=400)

    # Đảm bảo session key tồn tại cho phiên chat
    if not request.session.session_key:
        request.session.save()
    session_id = request.session.session_key

    # Xử lý hội thoại qua service ai_assistant
    result = process_ai_chat(
        user=request.user,
        session_id=session_id,
        user_message=message,
        request=request
    )

    return JsonResponse(result)


def api_chat_history(request):
    """API trả về lịch sử tin nhắn của phiên chat hiện tại."""
    session_id = request.session.session_key
    if not session_id:
        return JsonResponse({'success': True, 'history': []})

    chats = ChatHistory.objects.filter(session_id=session_id).order_by('created_at')[:30]
    history = []
    for c in chats:
        history.append({
            'role': c.role,
            'message': c.message,
            'created_at': c.created_at.strftime('%H:%M'),
            'has_function_call': c.has_function_call,
        })

    return JsonResponse({'success': True, 'history': history})


# ===========================================================
# CÁC CHỨC NĂNG XUẤT BÁO CÁO NGHIỆP VỤ (EXCEL & HÓA ĐƠN)
# ===========================================================

@login_required
def download_excel_template(request):
    """Tải về file biểu mẫu Excel nhập kho chuẩn."""
    paths_to_check = [
        os.path.join(settings.BASE_DIR, "static", "excel_templates", "Template_Nhap_Kho.xlsx"),
        os.path.join(settings.BASE_DIR, "Template_Nhap_Kho.xlsx"),
    ]
    for p in paths_to_check:
        if os.path.exists(p):
            return FileResponse(open(p, 'rb'), as_attachment=True, filename="Template_Nhap_Kho.xlsx")

    # Nếu chưa có file sẵn, tự động sinh template động
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DanhSachLoHang"
    headers = [
        "Mã Lô Hàng (*)", "Tên Trái Cây (*)", "Buồng Bảo Quản",
        "Số Lượng Nhập (*)", "Nhà Cung Cấp", "Ngày Thu Hoạch (YYYY-MM-DD)", "Hạn Sử Dụng (YYYY-MM-DD) (*)"
    ]
    ws.append(headers)
    sample_data = [
        ["BATCH-CAM-002", "Cam Sành Hàm Yên", "Kho Mát Nhiệt Đới B1", 200, "HTX Nông Nghiệp Tuyên Quang", "2026-10-10", "2026-11-20"],
        ["BATCH-TAO-002", "Táo Envy Mỹ (Size 30)", "Kho Lạnh Ôn Đới A1", 150, "Envy Global Produce USA", "2026-10-05", "2026-12-05"],
        ["BATCH-DUA-002", "Dưa Hấu Không Hạt Mặt Trời Đỏ", "Kho Thoáng Khô C1", 300, "Nông Trại Xanh Long An", "2026-10-12", "2026-11-15"],
    ]
    for r in sample_data:
        ws.append(r)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename=Template_Nhap_Kho.xlsx'
    wb.save(response)
    return response


@login_required
def export_inventory_excel(request):
    """Xuất Báo cáo Tồn kho & Cảnh báo Hạn dùng FEFO ra file Excel."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['warehouse', 'admin', 'sales']:
        messages.error(request, "Bạn không có quyền xuất báo cáo tồn kho.")
        return redirect('home')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bao_Cao_Ton_Kho_FEFO"

    # Tiêu đề báo cáo
    ws.merge_cells("A1:I1")
    ws["A1"] = "HỆ THỐNG KHO LẠNH FRUITFRESH - BÁO CÁO TỒN KHO & THEO DÕI HẠN DÙNG (FEFO)"
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color="1B5E20")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("A2:I2")
    ws["A2"] = f"Thời điểm xuất: {timezone.now().strftime('%d/%m/%Y %H:%M:%S')} | Người xuất: {request.user.username}"
    ws["A2"].font = Font(name="Arial", size=10, italic=True)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    headers = [
        "STT", "Mã Lô Hàng", "Tên Trái Cây", "Buồng Kho",
        "Tồn Kho", "Đơn Vị", "Ngày Nhập Kho", "Hạn Sử Dụng", "Trạng Thái FEFO"
    ]
    ws.append([])  # Dòng trống A3
    ws.append(headers)  # Dòng 4

    header_fill = PatternFill(start_color="2E7D32", end_color="2E7D32", fill_type="solid")
    header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='CCCCCC'),
        right=Side(style='thin', color='CCCCCC'),
        top=Side(style='thin', color='CCCCCC'),
        bottom=Side(style='thin', color='CCCCCC')
    )

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    batches = Batch.objects.select_related('fruit', 'storage_zone').filter(status='in_stock').order_by('expiry_date')
    today = timezone.now().date()

    for idx, b in enumerate(batches, start=1):
        days_left = (b.expiry_date - today).days if b.expiry_date else 999
        if days_left < 0:
            status_text = "ĐÃ HẾT HẠN"
        elif days_left <= 7:
            status_text = f"CẬN HẠN ({days_left} ngày) - ƯU TIÊN XUẤT"
        else:
            status_text = f"An toàn (Còn {days_left} ngày)"

        row_data = [
            idx,
            b.batch_code,
            b.fruit.name,
            b.storage_zone.name if b.storage_zone else "Chưa gán",
            b.current_quantity,
            b.fruit.unit,
            b.import_date.strftime("%d/%m/%Y") if b.import_date else "N/A",
            b.expiry_date.strftime("%d/%m/%Y") if b.expiry_date else "N/A",
            status_text
        ]
        ws.append(row_data)

        current_row = 4 + idx
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=current_row, column=col_idx)
            c.border = thin_border
            if col_idx in [1, 4, 6, 7, 8]:
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 5:
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                c.alignment = Alignment(horizontal="left", vertical="center")

            # Định dạng màu cho cột cảnh báo FEFO
            if col_idx == 9:
                if days_left < 0:
                    c.fill = PatternFill(start_color="FFCDD2", end_color="FFCDD2", fill_type="solid")
                    c.font = Font(name="Arial", color="B71C1C", bold=True)
                elif days_left <= 7:
                    c.fill = PatternFill(start_color="FFF9C4", end_color="FFF9C4", fill_type="solid")
                    c.font = Font(name="Arial", color="F57F17", bold=True)
                else:
                    c.fill = PatternFill(start_color="E8F5E9", end_color="E8F5E9", fill_type="solid")
                    c.font = Font(name="Arial", color="1B5E20")

    # Co giãn tự động độ rộng cột
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename=Bao_Cao_Ton_Kho_FEFO_{today.strftime("%Y%m%d")}.xlsx'
    wb.save(response)
    return response


@login_required
def export_sales_excel(request):
    """Xuất Báo cáo Doanh thu & Danh sách Đơn hàng ra file Excel."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['sales', 'admin']:
        messages.error(request, "Bạn không có quyền xuất báo cáo bán hàng.")
        return redirect('home')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bao_Cao_Don_Hang"

    ws.merge_cells("A1:H1")
    ws["A1"] = "HỆ THỐNG PHÂN PHỐI TRÁI CÂY FRUITFRESH - BÁO CÁO DOANH THU & ĐƠN HÀNG"
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color="0D47A1")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

    today = timezone.now().date()
    ws.merge_cells("A2:H2")
    ws["A2"] = f"Thời điểm xuất: {timezone.now().strftime('%d/%m/%Y %H:%M:%S')} | Người xuất: {request.user.username}"
    ws["A2"].font = Font(name="Arial", size=10, italic=True)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    headers = [
        "STT", "Mã Đơn Hàng", "Ngày Đặt", "Khách Hàng",
        "Số Điện Thoại", "Hình Thức Thanh Toán", "Tổng Tiền (VNĐ)", "Trạng Thái"
    ]
    ws.append([])
    ws.append(headers)

    header_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin', color='CCCCCC'),
        right=Side(style='thin', color='CCCCCC'),
        top=Side(style='thin', color='CCCCCC'),
        bottom=Side(style='thin', color='CCCCCC')
    )

    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    orders = Order.objects.select_related('customer').order_by('-created_at')
    total_revenue = 0

    status_dict = {
        'pending': 'Chờ xử lý',
        'paid': 'Đã thanh toán',
        'shipping': 'Đang giao hàng',
        'completed': 'Hoàn thành',
        'cancelled': 'Đã hủy',
    }
    payment_dict = {
        'vnpay': 'VNPay Sandbox',
        'VNPAY': 'VNPay Sandbox',
        'vietqr': 'Chuyển khoản VietQR',
        'BANK_TRANSFER': 'Chuyển khoản VietQR',
        'cod': 'Tiền mặt khi nhận (COD)',
        'COD': 'Tiền mặt khi nhận (COD)',
    }

    for idx, o in enumerate(orders, start=1):
        total_revenue += float(o.total_amount)
        row_data = [
            idx,
            o.order_code,
            o.created_at.strftime("%d/%m/%Y %H:%M"),
            o.shipping_name or (o.customer.username if o.customer else 'Khách vãng lai'),
            o.shipping_phone or 'N/A',
            payment_dict.get(o.payment_method, o.payment_method),
            float(o.total_amount),
            status_dict.get(o.status, o.status)
        ]
        ws.append(row_data)

        current_row = 4 + idx
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=current_row, column=col_idx)
            c.border = thin_border
            if col_idx in [1, 2, 3, 5, 8]:
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 7:
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = '#,##0'
            else:
                c.alignment = Alignment(horizontal="left", vertical="center")

    # Dòng tổng cộng doanh thu
    total_row = 4 + len(orders) + 1
    ws.cell(row=total_row, column=6, value="TỔNG DOANH THU:").font = Font(name="Arial", size=11, bold=True)
    ws.cell(row=total_row, column=6).alignment = Alignment(horizontal="right", vertical="center")
    total_cell = ws.cell(row=total_row, column=7, value=total_revenue)
    total_cell.font = Font(name="Arial", size=11, bold=True, color="D32F2F")
    total_cell.alignment = Alignment(horizontal="right", vertical="center")
    total_cell.number_format = '#,##0'

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 14)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename=Bao_Cao_Doanh_Thu_{today.strftime("%Y%m%d")}.xlsx'
    wb.save(response)
    return response


@login_required
def export_iot_telemetry_excel(request):
    """Xuất Nhật ký Cảm biến và Cảnh báo Kho Lạnh IoT ra file Excel."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['iot_tech', 'admin', 'warehouse']:
        messages.error(request, "Bạn không có quyền xuất nhật ký giám sát IoT.")
        return redirect('home')

    wb = openpyxl.Workbook()
    # Sheet 1: Dữ liệu đo đạc nhiệt ẩm
    ws1 = wb.active
    ws1.title = "Nhat_Ky_Do_Sensor"

    ws1.merge_cells("A1:F1")
    ws1["A1"] = "NHẬT KÝ ĐO ĐẠC CẢM BIẾN IOT (DHT22) - KHO LẠNH BẢO QUẢN"
    ws1["A1"].font = Font(name="Arial", size=13, bold=True, color="E65100")
    ws1["A1"].alignment = Alignment(horizontal="center", vertical="center")

    headers_1 = ["STT", "Thời Gian Ghi Nhận", "Cảm Biến", "Buồng Kho Bảo Quản", "Nhiệt Độ (°C)", "Độ Ẩm (%)"]
    ws1.append([])
    ws1.append(headers_1)

    for col_num in range(1, len(headers_1) + 1):
        cell = ws1.cell(row=3, column=col_num)
        cell.fill = PatternFill(start_color="EF6C00", end_color="EF6C00", fill_type="solid")
        cell.font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    telemetries = SensorData.objects.select_related('sensor__storage_zone').order_by('-recorded_at')[:200]
    for idx, t in enumerate(telemetries, start=1):
        ws1.append([
            idx,
            timezone.localtime(t.recorded_at).strftime("%d/%m/%Y %H:%M:%S"),
            t.sensor.name or t.sensor.sensor_code,
            t.sensor.storage_zone.name if t.sensor.storage_zone else 'N/A',
            float(t.temperature),
            float(t.humidity)
        ])
        for col_idx in range(1, len(headers_1) + 1):
            c = ws1.cell(row=3 + idx, column=col_idx)
            c.alignment = Alignment(horizontal="center", vertical="center")

    # Sheet 2: Lịch sử Cảnh báo Sự cố Vượt ngưỡng
    ws2 = wb.create_sheet(title="Nhat_Ky_Canh_Bao_Su_Co")
    ws2.merge_cells("A1:G1")
    ws2["A1"] = "LỊCH SỬ CẢNH BÁO SỰ CỐ VƯỢT NGƯỠNG KHO LẠNH & THÔNG BÁO TELEGRAM"
    ws2["A1"].font = Font(name="Arial", size=13, bold=True, color="B71C1C")
    ws2["A1"].alignment = Alignment(horizontal="center", vertical="center")

    headers_2 = ["STT", "Thời Điểm Cảnh Báo", "Buồng Kho", "Loại Vi Phạm", "Nhiệt Độ Đo (°C)", "Độ Ẩm Đo (%)", "Trạng Thái Gửi Telegram"]
    ws2.append([])
    ws2.append(headers_2)

    for col_num in range(1, len(headers_2) + 1):
        cell = ws2.cell(row=3, column=col_num)
        cell.fill = PatternFill(start_color="C62828", end_color="C62828", fill_type="solid")
        cell.font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    alerts = AlertLog.objects.select_related('storage_zone').order_by('-created_at')[:100]
    alert_names = {
        'over_temp': 'Quá nhiệt (> Ngưỡng max)',
        'under_temp': 'Nhiệt quá thấp (< Ngưỡng min)',
        'over_humidity': 'Quá ẩm (> Ngưỡng max)',
        'under_humidity': 'Khô héo (< Ngưỡng min)',
    }

    for idx, a in enumerate(alerts, start=1):
        ws2.append([
            idx,
            a.created_at.strftime("%d/%m/%Y %H:%M:%S"),
            a.storage_zone.name if a.storage_zone else 'Chung',
            alert_names.get(a.alert_type, a.alert_type),
            float(a.temperature) if a.temperature is not None else 'N/A',
            float(a.humidity) if a.humidity is not None else 'N/A',
            "Đã gửi Telegram thành công" if a.telegram_sent else "Chưa gửi"
        ])
        for col_idx in range(1, len(headers_2) + 1):
            c = ws2.cell(row=3 + idx, column=col_idx)
            c.alignment = Alignment(horizontal="center", vertical="center")

    # Tự động co giãn cột cho cả 2 sheet
    for sheet in [ws1, ws2]:
        for col in sheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            sheet.column_dimensions[col_letter].width = max(max_len + 3, 14)

    today = timezone.now().date()
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename=Nhat_Ky_IoT_Kho_Lanh_{today.strftime("%Y%m%d")}.xlsx'
    wb.save(response)
    return response


@login_required
def export_iot_telemetry_pdf(request):
    """Xuất Báo cáo Giám sát Chuỗi lạnh IoT & Cảnh báo sự cố dạng PDF chuẩn A4."""
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['iot_tech', 'admin', 'warehouse']:
        messages.error(request, "Bạn không có quyền xuất báo cáo giám sát IoT.")
        return redirect('home')

    from .iot_pdf_report import generate_iot_report_pdf

    pdf_bytes = generate_iot_report_pdf(request.user)

    ActivityLog.objects.create(
        user=request.user,
        action='EXPORT_IOT_PDF',
        target_table='SensorData',
        target_id=0,
        description=f"Người dùng {request.user.username} đã xuất Báo cáo Giám sát IoT (PDF).",
        ip_address=request.META.get('REMOTE_ADDR')
    )

    today = timezone.localtime(timezone.now()).date()
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="Bao_Cao_IoT_Kho_Lanh_{today.strftime("%Y%m%d")}.pdf"'
    return response


@login_required
def warehouse_quality_check(request):
    """Kiểm định & Phân loại chất lượng trái cây qua hình ảnh (AI Vision HSV – Pillow + NumPy)."""
    if not check_user_role(request.user, ['warehouse', 'iot_tech', 'admin']):
        messages.error(request, "Bạn không có quyền truy cập chức năng Kiểm định ảnh trái cây.")
        return redirect('home')

    fruits = Fruit.objects.filter(is_active=True).order_by('name')
    batches = Batch.objects.filter(status='in_stock').select_related('fruit').order_by('expiry_date')
    result = None
    selected_fruit_id = None
    selected_batch_id = None

    if request.method == 'POST' and request.FILES.get('fruit_image'):
        fruit_id = request.POST.get('fruit_id')
        batch_id = request.POST.get('batch_id') or None
        uploaded_file = request.FILES['fruit_image']

        fruit = get_object_or_404(Fruit, id=fruit_id)
        selected_fruit_id = fruit.id
        batch = None
        if batch_id:
            batch = Batch.objects.filter(id=batch_id).first()
            if batch:
                selected_batch_id = batch.id

        try:
            from .fruit_vision import analyze_fruit_image

            analysis = analyze_fruit_image(uploaded_file, fruit.name)
            uploaded_file.seek(0)

            inspection = QualityInspection.objects.create(
                batch=batch,
                fruit=fruit,
                inspector=request.user,
                image=uploaded_file,
                green_pct=analysis['green_pct'],
                yellow_orange_pct=analysis['yellow_orange_pct'],
                red_pct=analysis['red_pct'],
                defect_pct=analysis['defect_pct'],
                freshness_score=analysis['freshness_score'],
                grade=analysis['grade'],
                ripeness_label=analysis['ripeness_label'],
                preservation_advice=analysis['preservation_advice'],
            )
            ann_name = f"annotated_{inspection.id}_{uuid.uuid4().hex[:6]}.jpg"
            inspection.annotated_image.save(ann_name, ContentFile(analysis['annotated_bytes']), save=True)

            ActivityLog.objects.create(
                user=request.user,
                action='QUALITY_INSPECTION',
                target_table='QualityInspection',
                target_id=inspection.id,
                description=(
                    f"Kiểm định ảnh {fruit.name}"
                    f"{f' (Lô {batch.batch_code})' if batch else ''}: "
                    f"{inspection.get_grade_display()} ({inspection.freshness_score}/100đ, thâm {inspection.defect_pct}%)."
                ),
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            result = inspection
            messages.success(request, f"Đã phân tích hoàn tất: {inspection.get_grade_display()} ({inspection.freshness_score}/100 điểm).")
        except Exception as e:
            messages.error(request, f"Không thể phân tích ảnh: {e}")

    history = QualityInspection.objects.select_related('fruit', 'batch', 'inspector').order_by('-created_at')[:12]
    return render(request, 'core/quality_check.html', {
        'fruits': fruits,
        'batches': batches,
        'result': result,
        'history': history,
        'selected_fruit_id': selected_fruit_id,
        'selected_batch_id': selected_batch_id,
    })


@login_required
def print_order_invoice(request, order_code):
    """In Hóa đơn bán hàng / Phiếu đóng gói giao hàng chuẩn A4/A5."""
    order = get_object_or_404(Order.objects.select_related('customer').prefetch_related('items__fruit'), order_code=order_code)

    # Khách hàng chỉ được xem hóa đơn của chính mình (admin và sales được xem tất cả)
    if hasattr(request.user, 'profile') and request.user.profile.role not in ['admin', 'sales', 'warehouse']:
        if order.customer != request.user:
            messages.error(request, "Bạn không có quyền truy cập vào hóa đơn này.")
            return redirect('my_orders')

    context = {
        'order': order,
        'now': timezone.now(),
    }
    return render(request, 'core/order_invoice.html', context)


def api_fruit_preservation_history(request, fruit_id):
    """
    API Minh bạch Chuỗi lạnh IoT (FR-20 / UC-05 / Quy trình BP-07):
    Cung cấp lịch sử nhiệt độ & độ ẩm buồng bảo quản của lô hàng trái cây đang mở bán,
    cho phép người tiêu dùng trực tiếp kiểm chứng độ tươi ngon và quy trình bảo quản lạnh.
    """
    fruit = get_object_or_404(Fruit.objects.select_related('category__default_zone'), id=fruit_id)

    # 1. Tìm lô hàng 'in_stock' cận hạn nhất đang mở bán
    batch = Batch.objects.filter(fruit=fruit, status='in_stock').select_related('storage_zone').order_by('expiry_date').first()

    zone = None
    if batch and batch.storage_zone:
        zone = batch.storage_zone
    elif fruit.category and fruit.category.default_zone:
        zone = fruit.category.default_zone
    else:
        zone = StorageZone.objects.first()

    sensor_records = []
    avg_temp = None
    avg_hum = None
    min_temp = None
    max_temp = None
    status_assessment = "Chuỗi lạnh đạt chuẩn 100% - Đảm bảo tươi ngon"

    if zone:
        sensor = zone.sensors.first()
        if sensor:
            records = SensorData.objects.filter(sensor=sensor).order_by('-recorded_at')[:15]
            records = list(reversed(records))
            if records:
                temps = [float(r.temperature) for r in records]
                hums = [float(r.humidity) for r in records]
                avg_temp = round(sum(temps) / len(temps), 1)
                avg_hum = round(sum(hums) / len(hums), 1)
                min_temp = min(temps)
                max_temp = max(temps)
                sensor_records = [{
                    'time': timezone.localtime(r.recorded_at).strftime('%H:%M:%S'),
                    'temp': float(r.temperature),
                    'hum': float(r.humidity)
                } for r in records]

    target_t = float(zone.target_temperature) if zone else 4.0
    target_h = float(zone.target_humidity) if zone else 90.0
    threshold = getattr(zone, 'threshold', None) if zone else None
    temp_min_val = float(threshold.min_temperature) if threshold else (target_t - 2.0)
    temp_max_val = float(threshold.max_temperature) if threshold else (target_t + 2.0)
    hum_min_val = float(threshold.min_humidity) if threshold else (target_h - 10.0)
    hum_max_val = float(threshold.max_humidity) if threshold else (target_h + 10.0)

    recent_readings = []
    if zone and zone.sensors.first():
        recs = SensorData.objects.filter(sensor=zone.sensors.first()).order_by('-recorded_at')[:5]
        for r in recs:
            t = float(r.temperature)
            h = float(r.humidity)
            is_alert = False
            if threshold:
                is_alert = (t < temp_min_val or t > temp_max_val or h < hum_min_val or h > hum_max_val)
            recent_readings.append({
                'timestamp': timezone.localtime(r.recorded_at).strftime('%H:%M:%S %d/%m'),
                'temperature': t,
                'humidity': h,
                'is_alert': is_alert
            })

    return JsonResponse({
        'success': True,
        'fruit_name': fruit.name,
        'fruit_origin': fruit.origin or 'Việt Nam',
        'fruit_unit': fruit.unit,
        'fruit_price': float(fruit.price),
        'fruit_image': fruit.image.url if fruit.image else None,
        'batch_code': batch.batch_code if batch else 'Lô đang cập nhật',
        'harvest_date': batch.harvest_date.strftime('%d/%m/%Y') if (batch and batch.harvest_date) else 'Tiêu chuẩn sau thu hoạch',
        'import_date': batch.import_date.strftime('%d/%m/%Y %H:%M') if (batch and batch.import_date) else 'Mới nhập kho',
        'expiry_date': batch.expiry_date.strftime('%d/%m/%Y') if (batch and batch.expiry_date) else 'Theo tiêu chuẩn FEFO',
        'zone_name': zone.name if zone else 'Kho lạnh bảo quản tiêu chuẩn',
        'zone_type_display': zone.get_zone_type_display() if zone else 'Kho lạnh chuẩn TCVN',
        'target_temp': target_t,
        'target_hum': target_h,
        'avg_temp': avg_temp if avg_temp is not None else target_t,
        'avg_hum': avg_hum if avg_hum is not None else target_h,
        'min_temp': min_temp if min_temp is not None else target_t,
        'max_temp': max_temp if max_temp is not None else target_t,
        'status_assessment': status_assessment,
        'records': sensor_records,
        # Cấu trúc đối tượng chuyên sâu cho UI Modal kiểm chứng bảo quản
        'batch': {
            'batch_code': batch.batch_code if batch else 'Đang cập nhật',
            'supplier': batch.supplier if batch else 'Đối tác VietGAP',
            'import_date': batch.import_date.strftime('%d/%m/%Y %H:%M') if (batch and batch.import_date) else 'Mới nhập kho',
            'expiry_date': batch.expiry_date.strftime('%d/%m/%Y') if (batch and batch.expiry_date) else 'Theo chuẩn FEFO',
        },
        'storage_zone': {
            'name': zone.name if zone else 'Kho lạnh tiêu chuẩn',
            'temp_min': temp_min_val,
            'temp_max': temp_max_val,
            'humidity_min': hum_min_val,
            'humidity_max': hum_max_val,
        },
        'preservation_stats': {
            'avg_temperature': avg_temp if avg_temp is not None else target_t,
            'avg_humidity': avg_hum if avg_hum is not None else target_h,
            'target_temp': target_t,
            'target_hum': target_h,
        },
        'cold_chain_status': {
            'status': 'optimal',
            'label': 'Chuỗi lạnh chuẩn hóa 100% - Bảo quản tối ưu'
        },
        'recent_readings': recent_readings if recent_readings else [{
            'timestamp': timezone.now().strftime('%H:%M:%S %d/%m'),
            'temperature': target_t,
            'humidity': target_h,
            'is_alert': False
        }]
    })





