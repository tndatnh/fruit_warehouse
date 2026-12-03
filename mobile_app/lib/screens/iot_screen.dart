import 'package:flutter/material.dart';
import '../services/api_service.dart';

class IotScreen extends StatefulWidget {
  const IotScreen({super.key});

  @override
  State<IotScreen> createState() => _IotScreenState();
}

class _IotScreenState extends State<IotScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _zones = [];
  List<dynamic> _alerts = [];

  @override
  void initState() {
    super.initState();
    _loadIot();
  }

  Future<void> _loadIot() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await ApiService.getIotStatus();
      if (!mounted) return;
      if (res['success'] == true) {
        setState(() {
          _zones = res['zones'] as List<dynamic>? ?? [];
          _alerts = res['recent_alerts'] as List<dynamic>? ?? [];
        });
      } else {
        setState(() => _error = res['message']?.toString());
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Lỗi kết nối IoT: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _loadIot,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? ListView(
                  children: [
                    Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(_error!, style: const TextStyle(color: Colors.red)),
                    ),
                  ],
                )
              : ListView(
                  padding: const EdgeInsets.all(14),
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Trạng thái Buồng Kho Lạnh',
                            style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                        IconButton(
                            onPressed: _loadIot, icon: const Icon(Icons.refresh)),
                      ],
                    ),
                    ..._zones.map((z) {
                      final zone = z as Map<String, dynamic>;
                      final isAlert = zone['is_alert'] == true;
                      final temp = zone['temperature'];
                      final hum = zone['humidity'];
                      return Card(
                        margin: const EdgeInsets.only(bottom: 12),
                        color: isAlert ? Colors.red.shade50 : Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                          side: BorderSide(
                            color: isAlert ? Colors.red : Colors.green.shade200,
                            width: isAlert ? 1.5 : 1,
                          ),
                        ),
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Text(zone['name'].toString(),
                                        style: const TextStyle(
                                            fontWeight: FontWeight.bold, fontSize: 15)),
                                  ),
                                  Chip(
                                    label: Text(
                                      isAlert ? 'CẢNH BÁO' : 'AN TOÀN',
                                      style: const TextStyle(
                                          color: Colors.white, fontSize: 11),
                                    ),
                                    backgroundColor:
                                        isAlert ? Colors.red : const Color(0xFF198754),
                                  ),
                                ],
                              ),
                              Text(
                                  'Cảm biến: ${zone['sensor_code']} • Cập nhật: ${zone['recorded_at']}',
                                  style: const TextStyle(
                                      fontSize: 12, color: Colors.black54)),
                              const SizedBox(height: 10),
                              Row(
                                children: [
                                  Expanded(
                                    child: _metricBox(
                                      Icons.thermostat,
                                      'Nhiệt độ',
                                      temp != null ? '$temp°C' : '--',
                                      isAlert ? Colors.red : Colors.blue.shade700,
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: _metricBox(
                                      Icons.water_drop,
                                      'Độ ẩm',
                                      hum != null ? '$hum%' : '--',
                                      Colors.teal.shade700,
                                    ),
                                  ),
                                ],
                              ),
                              if (isAlert &&
                                  (zone['alert_reason']?.toString().isNotEmpty ??
                                      false)) ...[
                                const SizedBox(height: 8),
                                Text('⚠️ ${zone['alert_reason']}',
                                    style: const TextStyle(
                                        color: Colors.red,
                                        fontWeight: FontWeight.w600,
                                        fontSize: 12)),
                              ],
                            ],
                          ),
                        ),
                      );
                    }),
                    if (_alerts.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      const Text('Cảnh báo Telegram gần đây',
                          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                      const SizedBox(height: 8),
                      ..._alerts.map((a) {
                        final alert = a as Map<String, dynamic>;
                        return Card(
                          child: ListTile(
                            dense: true,
                            leading: const Icon(Icons.warning_amber_rounded,
                                color: Colors.orange),
                            title: Text(
                                '${alert['zone_name']} - ${alert['alert_type']}'),
                            subtitle: Text(
                                '${alert['temperature']}°C / ${alert['humidity']}% • ${alert['created_at']}'),
                            trailing: Icon(
                              alert['telegram_sent'] == true
                                  ? Icons.send
                                  : Icons.schedule,
                              size: 16,
                              color: Colors.blue,
                            ),
                          ),
                        );
                      }),
                    ],
                  ],
                ),
    );
  }

  Widget _metricBox(IconData icon, String label, String value, Color color) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          Icon(icon, color: color, size: 22),
          const SizedBox(width: 8),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(fontSize: 11, color: Colors.black54)),
              Text(value,
                  style: TextStyle(
                      fontSize: 16, fontWeight: FontWeight.bold, color: color)),
            ],
          ),
        ],
      ),
    );
  }
}
