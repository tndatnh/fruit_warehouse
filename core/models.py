"""
Models definition for FruitWarehouse project.
Đề tài: NGHIÊN CỨU ỨNG DỤNG IOT TRONG GIÁM SÁT BẢO QUẢN VÀ QUẢN LÝ KHO TRÁI CÂY TÍCH HỢP AI
Sinh viên: Nguyễn Hoàng Tiến Đạt - MSSV: 1150080011
Tổng: 15 bảng chuẩn hóa 3NF trên Microsoft SQL Server.
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


# ===========================================================
# 1. HỒ SƠ VÀ PHÂN QUYỀN NGƯỜI DÙNG (PROFILE)
# ===========================================================
class Profile(models.Model):
    ROLE_CHOICES = (
        ('customer', 'Khách hàng'),
        ('sales', 'Nhân viên bán hàng'),
        ('warehouse', 'Thủ kho'),
        ('iot_tech', 'Kỹ thuật viên IoT'),
        ('admin', 'Quản trị viên'),
    )
    user = models.OneToOneField(
        User, on_delete=models.CASCADE,
        related_name='profile', verbose_name='Tài khoản'
    )
    role = models.CharField(
        'Vai trò', max_length=20,
        choices=ROLE_CHOICES, default='customer'
    )
    full_name = models.CharField('Họ và tên', max_length=100)
    phone = models.CharField('Số điện thoại', max_length=15, blank=True, null=True)
    address = models.CharField('Địa chỉ', max_length=255, blank=True, null=True)
    avatar = models.ImageField('Ảnh đại diện', upload_to='avatars/', blank=True, null=True)

    class Meta:
        db_table = 'Profile'
        verbose_name = 'Hồ sơ người dùng'
        verbose_name_plural = 'Danh sách hồ sơ người dùng'

    def __str__(self):
        return f"{self.full_name} ({self.get_role_display()})"


# ===========================================================
# 2. KHU VỰC BẢO QUẢN KHO LẠNH (STORAGE ZONE)
# ===========================================================
class StorageZone(models.Model):
    ZONE_TYPE_CHOICES = (
        ('cold', 'Kho lạnh ôn đới (0 - 4°C)'),
        ('cool', 'Kho mát nhiệt đới (12 - 15°C)'),
        ('dry', 'Kho thoáng khô ráo (20 - 25°C)'),
    )
    name = models.CharField('Tên buồng kho', max_length=100, unique=True)
    zone_type = models.CharField('Kiểu bảo quản', max_length=20, choices=ZONE_TYPE_CHOICES)
    location = models.CharField('Vị trí', max_length=100, blank=True, null=True)
    target_temperature = models.DecimalField('Nhiệt độ cài đặt (°C)', max_digits=5, decimal_places=2)
    target_humidity = models.DecimalField('Độ ẩm cài đặt (%)', max_digits=5, decimal_places=2)
    description = models.CharField('Mô tả', max_length=255, blank=True, null=True)

    class Meta:
        db_table = 'StorageZone'
        verbose_name = 'Khu vực bảo quản'
        verbose_name_plural = 'Danh sách khu vực bảo quản'

    def __str__(self):
        return f"{self.name} ({self.get_zone_type_display()})"


# ===========================================================
# 3. DANH MỤC TRÁI CÂY (CATEGORY)
# ===========================================================
class Category(models.Model):
    name = models.CharField('Tên danh mục', max_length=100, unique=True)
    slug = models.SlugField('Slug', max_length=120, unique=True)
    description = models.TextField('Mô tả', max_length=500, blank=True, null=True)
    default_zone = models.ForeignKey(
        StorageZone, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='categories', verbose_name='Buồng bảo quản đề xuất'
    )

    class Meta:
        db_table = 'Category'
        verbose_name = 'Danh mục trái cây'
        verbose_name_plural = 'Danh mục trái cây'

    def __str__(self):
        return self.name


# ===========================================================
# 4. SẢN PHẨM TRÁI CÂY (FRUIT)
# ===========================================================
class Fruit(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.CASCADE,
        related_name='fruits', verbose_name='Danh mục'
    )
    name = models.CharField('Tên trái cây', max_length=150)
    slug = models.SlugField('Slug URL', max_length=170, unique=True)
    price = models.DecimalField('Đơn giá (VNĐ)', max_digits=18, decimal_places=2)
    unit = models.CharField('Đơn vị', max_length=20, default='kg')
    stock = models.IntegerField('Tồn kho', default=0)
    origin = models.CharField('Xuất xứ', max_length=100, blank=True, null=True)
    description = models.TextField('Mô tả', blank=True, null=True)
    nutrition_info = models.TextField('Dinh dưỡng (cho AI RAG)', blank=True, null=True)
    image = models.ImageField('Hình ảnh', upload_to='fruits/', blank=True, null=True)
    is_active = models.BooleanField('Đang mở bán', default=True)

    class Meta:
        db_table = 'Fruit'
        verbose_name = 'Trái cây'
        verbose_name_plural = 'Danh sách trái cây'

    def __str__(self):
        return self.name


# ===========================================================
# 5. THIẾT BỊ CẢM BIẾN IOT (SENSOR)
# ===========================================================
class Sensor(models.Model):
    STATUS_CHOICES = (
        ('online', 'Hoạt động'),
        ('offline', 'Mất kết nối'),
        ('error', 'Lỗi cảm biến'),
    )
    sensor_code = models.CharField('Mã thiết bị', max_length=50, unique=True)
    name = models.CharField('Tên cảm biến', max_length=100)
    storage_zone = models.ForeignKey(
        StorageZone, on_delete=models.CASCADE,
        related_name='sensors', verbose_name='Khu vực lắp'
    )
    sensor_type = models.CharField('Dòng cảm biến', max_length=30, default='DHT22')
    status = models.CharField('Trạng thái', max_length=20, choices=STATUS_CHOICES, default='online')
    last_seen = models.DateTimeField('Tín hiệu cuối', blank=True, null=True)

    class Meta:
        db_table = 'Sensor'
        verbose_name = 'Thiết bị cảm biến'
        verbose_name_plural = 'Danh sách cảm biến'

    def __str__(self):
        return f"{self.name} ({self.sensor_code})"


# ===========================================================
# 6. NGƯỠNG AN TOÀN MÔI TRƯỜNG (THRESHOLD)
# ===========================================================
class Threshold(models.Model):
    storage_zone = models.OneToOneField(
        StorageZone, on_delete=models.CASCADE,
        related_name='threshold', verbose_name='Khu vực kho'
    )
    min_temperature = models.DecimalField('Nhiệt độ min (°C)', max_digits=5, decimal_places=2)
    max_temperature = models.DecimalField('Nhiệt độ max (°C)', max_digits=5, decimal_places=2)
    min_humidity = models.DecimalField('Độ ẩm min (%)', max_digits=5, decimal_places=2)
    max_humidity = models.DecimalField('Độ ẩm max (%)', max_digits=5, decimal_places=2)
    is_alert_enabled = models.BooleanField('Bật cảnh báo Telegram', default=True)
    updated_at = models.DateTimeField('Cập nhật lúc', auto_now=True)

    class Meta:
        db_table = 'Threshold'
        verbose_name = 'Ngưỡng an toàn kho'
        verbose_name_plural = 'Ngưỡng an toàn các buồng kho'

    def __str__(self):
        return f"Ngưỡng: {self.storage_zone.name}"


# ===========================================================
# 7. DỮ LIỆU ĐO ĐẠC CẢM BIẾN (SENSOR DATA)
# ===========================================================
class SensorData(models.Model):
    id = models.BigAutoField(primary_key=True)
    sensor = models.ForeignKey(
        Sensor, on_delete=models.CASCADE,
        related_name='measurements', verbose_name='Cảm biến'
    )
    temperature = models.DecimalField('Nhiệt độ (°C)', max_digits=5, decimal_places=2)
    humidity = models.DecimalField('Độ ẩm (%)', max_digits=5, decimal_places=2)
    recorded_at = models.DateTimeField('Thời điểm đo', default=timezone.now, db_index=True)

    class Meta:
        db_table = 'SensorData'
        verbose_name = 'Dữ liệu đo cảm biến'
        verbose_name_plural = 'Lịch sử đo đạc IoT'
        ordering = ['-recorded_at']

    def __str__(self):
        return f"{self.sensor.sensor_code} [{self.recorded_at.strftime('%H:%M:%S')}]: {self.temperature}°C, {self.humidity}%"


# ===========================================================
# 8. LÔ HÀNG VÀ MÃ QR (BATCH)
# ===========================================================
class Batch(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Chờ nhập kho'),
        ('in_stock', 'Trong kho'),
        ('exported', 'Đã xuất hết'),
        ('disposed', 'Đã hủy/hư hỏng'),
    )
    batch_code = models.CharField('Mã lô', max_length=50, unique=True)
    qr_code = models.CharField('Nội dung QR', max_length=100, unique=True)
    qr_image = models.ImageField('Ảnh QR', upload_to='qr_codes/', blank=True, null=True)
    fruit = models.ForeignKey(
        Fruit, on_delete=models.CASCADE,
        related_name='batches', verbose_name='Trái cây'
    )
    storage_zone = models.ForeignKey(
        StorageZone, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='batches', verbose_name='Buồng bảo quản'
    )
    initial_quantity = models.IntegerField('Số lượng ban đầu')
    current_quantity = models.IntegerField('Tồn hiện tại')
    supplier = models.CharField('Nhà cung cấp', max_length=150, blank=True, null=True)
    harvest_date = models.DateField('Ngày thu hoạch', blank=True, null=True)
    import_date = models.DateTimeField('Ngày nhập kho', blank=True, null=True)
    expiry_date = models.DateField('Hạn sử dụng (FEFO)', db_index=True)
    status = models.CharField('Trạng thái', max_length=20, choices=STATUS_CHOICES, default='pending')

    class Meta:
        db_table = 'Batch'
        verbose_name = 'Lô hàng'
        verbose_name_plural = 'Danh sách lô hàng'
        ordering = ['expiry_date']

    def __str__(self):
        return f"{self.batch_code} - {self.fruit.name} (HSD: {self.expiry_date})"


# ===========================================================
# 9. ĐƠN ĐẶT HÀNG (ORDER)
# ===========================================================
class Order(models.Model):
    PAYMENT_CHOICES = (
        ('COD', 'Thanh toán khi nhận hàng (COD)'),
        ('BANK_TRANSFER', 'Chuyển khoản VietQR'),
        ('VNPAY', 'Cổng thanh toán VNPay'),
    )
    STATUS_CHOICES = (
        ('pending', 'Chờ xác nhận'),
        ('confirmed', 'Đã xác nhận'),
        ('shipping', 'Đang giao hàng'),
        ('completed', 'Hoàn thành'),
        ('cancelled', 'Đã hủy'),
    )
    order_code = models.CharField('Mã hóa đơn', max_length=30, unique=True)
    customer = models.ForeignKey(
        User, on_delete=models.PROTECT,
        related_name='orders', verbose_name='Khách hàng'
    )
    total_amount = models.DecimalField('Tổng tiền (VNĐ)', max_digits=18, decimal_places=2)
    shipping_name = models.CharField('Người nhận', max_length=100)
    shipping_phone = models.CharField('SĐT nhận hàng', max_length=15)
    shipping_address = models.CharField('Địa chỉ giao', max_length=255)
    payment_method = models.CharField('Thanh toán', max_length=20, choices=PAYMENT_CHOICES, default='COD')
    status = models.CharField('Trạng thái', max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    notes = models.TextField('Ghi chú', blank=True, null=True)
    created_at = models.DateTimeField('Ngày đặt', default=timezone.now, db_index=True)
    updated_at = models.DateTimeField('Cập nhật', auto_now=True)

    class Meta:
        db_table = 'Order'
        verbose_name = 'Đơn hàng'
        verbose_name_plural = 'Danh sách đơn hàng'
        ordering = ['-created_at']

    def __str__(self):
        return f"Đơn #{self.order_code} - {self.get_status_display()}"


# ===========================================================
# 10. CHI TIẾT ĐƠN HÀNG (ORDER DETAIL)
# ===========================================================
class OrderDetail(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE,
        related_name='items', verbose_name='Đơn hàng'
    )
    fruit = models.ForeignKey(
        Fruit, on_delete=models.PROTECT,
        related_name='order_details', verbose_name='Trái cây'
    )
    batch = models.ForeignKey(
        Batch, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='order_details', verbose_name='Lô hàng xuất bán'
    )
    quantity = models.IntegerField('Số lượng')
    unit_price = models.DecimalField('Đơn giá lúc mua (VNĐ)', max_digits=18, decimal_places=2)
    subtotal = models.DecimalField('Thành tiền (VNĐ)', max_digits=18, decimal_places=2)

    class Meta:
        db_table = 'OrderDetail'
        verbose_name = 'Chi tiết đơn hàng'
        verbose_name_plural = 'Chi tiết các mặt hàng'

    def __str__(self):
        return f"{self.fruit.name} x {self.quantity}"


# ===========================================================
# 11. LỊCH SỬ CHAT AI (CHAT HISTORY)
# ===========================================================
class ChatHistory(models.Model):
    ROLE_CHOICES = (
        ('user', 'Người dùng'),
        ('assistant', 'Trợ lý ảo AI'),
    )
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='chats', verbose_name='Khách hàng'
    )
    session_id = models.CharField('Session ID', max_length=100)
    role = models.CharField('Vai trò', max_length=20, choices=ROLE_CHOICES)
    message = models.TextField('Nội dung')
    intent = models.CharField('Ý định', max_length=50, blank=True, null=True)
    has_function_call = models.BooleanField('Có gọi hàm thêm giỏ', default=False)
    created_at = models.DateTimeField('Thời gian', default=timezone.now)

    class Meta:
        db_table = 'ChatHistory'
        verbose_name = 'Lịch sử chat AI'
        verbose_name_plural = 'Lịch sử tương tác AI'
        ordering = ['created_at']

    def __str__(self):
        return f"[{self.role}] {self.message[:40]}..."


# ===========================================================
# 12. GIỎ HÀNG BỀN VỮNG (CART ITEM)
# ===========================================================
class CartItem(models.Model):
    ADDED_BY_CHOICES = (
        ('manual', 'Khách tự chọn'),
        ('ai_chatbot', 'AI Chatbot tự động thêm'),
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE,
        related_name='cart_items', verbose_name='Khách hàng'
    )
    fruit = models.ForeignKey(
        Fruit, on_delete=models.CASCADE,
        related_name='in_carts', verbose_name='Trái cây'
    )
    quantity = models.IntegerField('Số lượng', default=1)
    added_at = models.DateTimeField('Thêm vào lúc', default=timezone.now)
    added_by = models.CharField('Nguồn thêm', max_length=20, choices=ADDED_BY_CHOICES, default='manual')

    class Meta:
        db_table = 'CartItem'
        verbose_name = 'Mục giỏ hàng'
        verbose_name_plural = 'Giỏ hàng khách hàng'
        unique_together = ('user', 'fruit')

    def __str__(self):
        return f"{self.user.username} - {self.fruit.name} x{self.quantity}"

    @property
    def subtotal(self):
        return self.quantity * self.fruit.price


# ===========================================================
# 13. LỊCH SỬ CẢNH BÁO TELEGRAM (ALERT LOG)
# ===========================================================
class AlertLog(models.Model):
    ALERT_TYPE_CHOICES = (
        ('over_temp', 'Quá nhiệt'),
        ('under_temp', 'Dưới ngưỡng nhiệt'),
        ('over_humidity', 'Quá ẩm'),
        ('under_humidity', 'Dưới ngưỡng ẩm'),
    )
    sensor = models.ForeignKey(
        Sensor, on_delete=models.CASCADE,
        related_name='alerts', verbose_name='Cảm biến'
    )
    storage_zone = models.ForeignKey(
        StorageZone, on_delete=models.CASCADE,
        related_name='alerts', verbose_name='Buồng kho'
    )
    temperature = models.DecimalField('Nhiệt độ (°C)', max_digits=5, decimal_places=2)
    humidity = models.DecimalField('Độ ẩm (%)', max_digits=5, decimal_places=2)
    alert_type = models.CharField('Loại cảnh báo', max_length=30, choices=ALERT_TYPE_CHOICES)
    telegram_sent = models.BooleanField('Đã gửi Telegram', default=True)
    created_at = models.DateTimeField('Thời điểm', default=timezone.now, db_index=True)

    class Meta:
        db_table = 'AlertLog'
        verbose_name = 'Lịch sử cảnh báo'
        verbose_name_plural = 'Nhật ký cảnh báo IoT'
        ordering = ['-created_at']

    def __str__(self):
        sent = "✅" if self.telegram_sent else "⏸️"
        return f"{sent} [{self.get_alert_type_display()}] {self.storage_zone.name}"


# ===========================================================
# 14. NHẬT KÝ HOẠT ĐỘNG HỆ THỐNG (ACTIVITY LOG)
# ===========================================================
class ActivityLog(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='activity_logs', verbose_name='Người thực hiện'
    )
    action = models.CharField('Hành động', max_length=50)
    target_table = models.CharField('Bảng bị tác động', max_length=50)
    target_id = models.IntegerField('ID bản ghi', null=True, blank=True)
    description = models.CharField('Mô tả chi tiết', max_length=500)
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)
    created_at = models.DateTimeField('Thời điểm', default=timezone.now, db_index=True)

    class Meta:
        db_table = 'ActivityLog'
        verbose_name = 'Nhật ký hoạt động'
        verbose_name_plural = 'Nhật ký hoạt động hệ thống'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.action}] {self.description[:50]}..."


# ===========================================================
# 15. KIỂM ĐỊNH CHẤT LƯỢNG TRÁI CÂY BẰNG HÌNH ẢNH (AI VISION HSV)
# ===========================================================
class QualityInspection(models.Model):
    GRADE_CHOICES = (
        ('grade_1', 'Loại 1 – Tươi đạt chuẩn'),
        ('grade_2', 'Loại 2 – Chín rộ / Ưu tiên FEFO'),
        ('grade_3', 'Loại 3 – Dập úng / Cần cách ly'),
    )
    batch = models.ForeignKey(
        Batch, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='quality_inspections', verbose_name='Lô hàng kiểm định'
    )
    fruit = models.ForeignKey(
        Fruit, on_delete=models.CASCADE,
        related_name='quality_inspections', verbose_name='Loại trái cây'
    )
    inspector = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='quality_inspections', verbose_name='Người kiểm định'
    )
    image = models.ImageField('Ảnh mẫu gốc', upload_to='quality_checks/raw/')
    annotated_image = models.ImageField('Ảnh phân tích khoanh vùng', upload_to='quality_checks/annotated/', blank=True, null=True)
    green_pct = models.FloatField('% Xanh lục', default=0.0)
    yellow_orange_pct = models.FloatField('% Vàng – Cam', default=0.0)
    red_pct = models.FloatField('% Đỏ tươi', default=0.0)
    defect_pct = models.FloatField('% Vết thâm / Dập úng', default=0.0)
    freshness_score = models.IntegerField('Điểm độ tươi (0-100)', default=100)
    grade = models.CharField('Phân loại', max_length=20, choices=GRADE_CHOICES, default='grade_1')
    ripeness_label = models.CharField('Tình trạng sinh lý', max_length=150, blank=True)
    preservation_advice = models.TextField('Khuyến nghị bảo quản (TCVN)', blank=True)
    created_at = models.DateTimeField('Thời điểm kiểm định', default=timezone.now, db_index=True)

    class Meta:
        db_table = 'QualityInspection'
        verbose_name = 'Kiểm định ảnh trái cây'
        verbose_name_plural = 'Lịch sử kiểm định ảnh (AI Vision)'
        ordering = ['-created_at']

    def __str__(self):
        b_code = self.batch.batch_code if self.batch else 'Mẫu rời'
        return f"[{self.get_grade_display()}] {self.fruit.name} ({b_code}) - {self.freshness_score}đ"
