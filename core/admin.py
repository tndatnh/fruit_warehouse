"""
Admin site configuration for FruitWarehouse project.
Đăng ký toàn diện 14 models với giao diện tiếng Việt, lọc, tìm kiếm trực quan.
"""

from django.contrib import admin
from django.utils.safestring import mark_safe
from .models import (
    Profile, StorageZone, Category, Fruit,
    Sensor, Threshold, SensorData, Batch,
    Order, OrderDetail, ChatHistory, CartItem,
    AlertLog, ActivityLog, QualityInspection
)

# Custom Admin Site Header
admin.site.site_header = "HỆ THỐNG QUẢN LÝ KHO TRÁI CÂY IOT & AI"
admin.site.site_title = "Quản trị Kho Trái Cây"
admin.site.index_title = "Bảng điều khiển quản trị trung tâm"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'role_badge', 'phone', 'address')
    list_filter = ('role',)
    search_fields = ('user__username', 'full_name', 'phone')

    def role_badge(self, obj):
        colors = {
            'admin': '#dc3545',
            'warehouse': '#fd7e14',
            'sales': '#0dcaf0',
            'iot_tech': '#0d6efd',
            'customer': '#198754',
        }
        color = colors.get(obj.role, '#6c757d')
        return mark_safe(f'<span style="background-color: {color}; color: white; padding: 4px 10px; border-radius: 12px; font-weight: 600; font-size: 11px;">{obj.get_role_display()}</span>')
    role_badge.short_description = 'Vai trò'


@admin.register(StorageZone)
class StorageZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'zone_type', 'target_temperature', 'target_humidity', 'location')
    list_filter = ('zone_type',)
    search_fields = ('name', 'location')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'default_zone')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Fruit)
class FruitAdmin(admin.ModelAdmin):
    list_display = ('image_preview', 'name', 'category', 'price_display', 'stock', 'unit', 'origin', 'is_active')
    list_filter = ('category', 'is_active', 'origin')
    search_fields = ('name', 'description', 'nutrition_info')
    prepopulated_fields = {'slug': ('name',)}

    def image_preview(self, obj):
        if obj.image:
            return mark_safe(f'<img src="{obj.image.url}" width="42" height="42" style="border-radius: 8px; object-fit: cover; border: 1px solid #dee2e6;" />')
        return mark_safe('<span style="color: #adb5bd; font-size: 11px;">Chưa có</span>')
    image_preview.short_description = 'Ảnh'

    def price_display(self, obj):
        return f"{obj.price:,.0f} đ"
    price_display.short_description = 'Đơn giá'


@admin.register(Sensor)
class SensorAdmin(admin.ModelAdmin):
    list_display = ('sensor_code', 'name', 'storage_zone', 'sensor_type', 'status_badge', 'last_seen')
    list_filter = ('status', 'sensor_type', 'storage_zone')
    search_fields = ('sensor_code', 'name')

    def status_badge(self, obj):
        colors = {'online': '#198754', 'offline': '#6c757d', 'error': '#dc3545'}
        c = colors.get(obj.status, '#6c757d')
        return mark_safe(f'<span style="color: {c}; font-weight: bold;">● {obj.get_status_display()}</span>')
    status_badge.short_description = 'Trạng thái'


@admin.register(Threshold)
class ThresholdAdmin(admin.ModelAdmin):
    list_display = ('storage_zone', 'temp_range', 'humidity_range', 'is_alert_enabled', 'updated_at')

    def temp_range(self, obj):
        return f"{obj.min_temperature}°C ~ {obj.max_temperature}°C"
    temp_range.short_description = 'Nhiệt độ an toàn'

    def humidity_range(self, obj):
        return f"{obj.min_humidity}% ~ {obj.max_humidity}%"
    humidity_range.short_description = 'Độ ẩm an toàn'


@admin.register(SensorData)
class SensorDataAdmin(admin.ModelAdmin):
    list_display = ('id', 'sensor', 'temperature', 'humidity', 'recorded_at')
    list_filter = ('sensor', 'recorded_at')
    date_hierarchy = 'recorded_at'


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ('batch_code', 'fruit', 'storage_zone', 'current_quantity', 'expiry_date', 'status_badge')
    list_filter = ('status', 'storage_zone', 'fruit')
    search_fields = ('batch_code', 'qr_code', 'supplier')

    def status_badge(self, obj):
        colors = {'pending': '#fd7e14', 'in_stock': '#198754', 'exported': '#0d6efd', 'disposed': '#dc3545'}
        c = colors.get(obj.status, '#6c757d')
        return mark_safe(f'<span style="color: {c}; font-weight: bold;">● {obj.get_status_display()}</span>')
    status_badge.short_description = 'Trạng thái'


class OrderDetailInline(admin.TabularInline):
    model = OrderDetail
    extra = 0
    readonly_fields = ('subtotal',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_code', 'customer', 'total_display', 'payment_method', 'status', 'created_at')
    list_filter = ('status', 'payment_method', 'created_at')
    search_fields = ('order_code', 'shipping_name', 'shipping_phone')
    inlines = [OrderDetailInline]

    def total_display(self, obj):
        return f"{obj.total_amount:,.0f} đ"
    total_display.short_description = 'Tổng tiền'


@admin.register(ChatHistory)
class ChatHistoryAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'short_message', 'has_function_call', 'created_at')
    list_filter = ('role', 'has_function_call', 'created_at')
    search_fields = ('message', 'intent')

    def short_message(self, obj):
        return obj.message[:50] + "..." if len(obj.message) > 50 else obj.message
    short_message.short_description = 'Nội dung chat'


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('user', 'fruit', 'quantity', 'added_by', 'added_at')
    list_filter = ('added_by',)


@admin.register(AlertLog)
class AlertLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'storage_zone', 'sensor', 'alert_type', 'temperature', 'humidity', 'telegram_sent')
    list_filter = ('alert_type', 'telegram_sent', 'storage_zone')


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'target_table', 'description', 'ip_address')
    list_filter = ('action', 'target_table')
    search_fields = ('description', 'action')


@admin.register(QualityInspection)
class QualityInspectionAdmin(admin.ModelAdmin):
    list_display = ('fruit', 'batch', 'grade', 'freshness_score', 'defect_pct', 'inspector', 'created_at')
    list_filter = ('grade', 'fruit')
    search_fields = ('fruit__name', 'batch__batch_code', 'ripeness_label')
    readonly_fields = ('created_at',)
