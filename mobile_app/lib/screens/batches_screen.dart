import 'package:flutter/material.dart';
import '../services/api_service.dart';

class BatchesScreen extends StatefulWidget {
  final void Function(String batchCode) onSelectBatch;

  const BatchesScreen({super.key, required this.onSelectBatch});

  @override
  State<BatchesScreen> createState() => _BatchesScreenState();
}

class _BatchesScreenState extends State<BatchesScreen> {
  bool _loading = true;
  String? _error;
  String _filterStatus = '';
  List<dynamic> _batches = [];

  @override
  void initState() {
    super.initState();
    _loadBatches();
  }

  Future<void> _loadBatches() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await ApiService.getBatches(status: _filterStatus);
      if (!mounted) return;
      if (res['success'] == true) {
        setState(() => _batches = res['batches'] as List<dynamic>? ?? []);
      } else {
        setState(() => _error = res['message']?.toString());
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Lỗi tải dữ liệu: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            children: [
              _filterChip('Tất cả', ''),
              const SizedBox(width: 8),
              _filterChip('Trong kho', 'in_stock'),
              const SizedBox(width: 8),
              _filterChip('Chờ nhập kho', 'pending'),
              const SizedBox(width: 8),
              _filterChip('Đã xuất hết', 'exported'),
            ],
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _loadBatches,
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(child: Text(_error!, style: const TextStyle(color: Colors.red)))
                    : _batches.isEmpty
                        ? const Center(child: Text('Không có lô hàng nào.'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _batches.length,
                            itemBuilder: (context, idx) {
                              final b = _batches[idx] as Map<String, dynamic>;
                              final daysLeft = b['days_left'] as int?;
                              final isNearExpiry = daysLeft != null && daysLeft <= 15;
                              return Card(
                                margin: const EdgeInsets.only(bottom: 10),
                                shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(14)),
                                child: ListTile(
                                  contentPadding: const EdgeInsets.symmetric(
                                      horizontal: 14, vertical: 8),
                                  leading: CircleAvatar(
                                    backgroundColor: isNearExpiry
                                        ? Colors.red.shade50
                                        : const Color(0xFF198754).withValues(alpha: 0.12),
                                    child: Icon(
                                      Icons.inventory_2,
                                      color: isNearExpiry
                                          ? Colors.red
                                          : const Color(0xFF198754),
                                    ),
                                  ),
                                  title: Text(
                                    '${b['fruit_name']} (${b['batch_code']})',
                                    style: const TextStyle(
                                        fontWeight: FontWeight.bold, fontSize: 14),
                                  ),
                                  subtitle: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      const SizedBox(height: 4),
                                      Text(
                                          'Tồn: ${b['current_quantity']} ${b['unit']} • ${b['zone_name']}'),
                                      Text(
                                        'HSD: ${b['expiry_date']}${daysLeft != null ? " (Còn $daysLeft ngày)" : ""}',
                                        style: TextStyle(
                                          color: isNearExpiry
                                              ? Colors.red.shade700
                                              : Colors.black54,
                                          fontWeight: isNearExpiry
                                              ? FontWeight.w600
                                              : FontWeight.normal,
                                        ),
                                      ),
                                    ],
                                  ),
                                  trailing: const Icon(Icons.qr_code_scanner,
                                      color: Color(0xFF198754)),
                                  onTap: () =>
                                      widget.onSelectBatch(b['batch_code'].toString()),
                                ),
                              );
                            },
                          ),
          ),
        ),
      ],
    );
  }

  Widget _filterChip(String label, String statusValue) {
    final selected = _filterStatus == statusValue;
    return ChoiceChip(
      label: Text(label),
      selected: selected,
      selectedColor: const Color(0xFF198754).withValues(alpha: 0.2),
      onSelected: (_) {
        setState(() => _filterStatus = statusValue);
        _loadBatches();
      },
    );
  }
}
