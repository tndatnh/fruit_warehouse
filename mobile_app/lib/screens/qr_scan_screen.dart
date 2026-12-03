import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import '../services/api_service.dart';

class QrScanScreen extends StatefulWidget {
  final String? initialCode;
  final VoidCallback? onCodeConsumed;

  const QrScanScreen({super.key, this.initialCode, this.onCodeConsumed});

  @override
  State<QrScanScreen> createState() => _QrScanScreenState();
}

class _QrScanScreenState extends State<QrScanScreen> {
  final _manualCtrl = TextEditingController();
  final _qtyCtrl = TextEditingController();
  MobileScannerController? _scannerCtrl;

  bool _isScanning = false;
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _batch;
  List<dynamic> _zones = [];
  int? _selectedZoneId;
  Map<String, dynamic>? _fefoResult;
  String _outboundReason = 'Xuất bán thường';
  String _actionMode = 'outbound'; // 'inbound' | 'outbound'

  @override
  void initState() {
    super.initState();
    _checkInitialCode();
  }

  @override
  void didUpdateWidget(covariant QrScanScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialCode != null && widget.initialCode != oldWidget.initialCode) {
      _checkInitialCode();
    }
  }

  void _checkInitialCode() {
    if (widget.initialCode != null && widget.initialCode!.isNotEmpty) {
      final code = widget.initialCode!;
      widget.onCodeConsumed?.call();
      _manualCtrl.text = code;
      _lookupBatch(code);
    }
  }

  @override
  void dispose() {
    _scannerCtrl?.dispose();
    _manualCtrl.dispose();
    _qtyCtrl.dispose();
    super.dispose();
  }

  void _toggleScanner() {
    setState(() {
      if (_isScanning) {
        _scannerCtrl?.dispose();
        _scannerCtrl = null;
        _isScanning = false;
      } else {
        _scannerCtrl = MobileScannerController();
        _isScanning = true;
      }
    });
  }

  Future<void> _lookupBatch(String code) async {
    if (code.trim().isEmpty) return;
    setState(() {
      _loading = true;
      _error = null;
      _fefoResult = null;
    });
    try {
      final res = await ApiService.getBatchInfo(code);
      if (!mounted) return;
      if (res['success'] == true) {
        final batch = res['batch'] as Map<String, dynamic>;
        final zones = res['zones'] as List<dynamic>? ?? [];
        setState(() {
          _batch = batch;
          _zones = zones;
          _selectedZoneId = batch['zone_id'] as int? ??
              (zones.isNotEmpty ? zones.first['id'] as int : null);
          _qtyCtrl.text = (batch['current_quantity'] ?? 1).toString();
          _actionMode = batch['status'] == 'pending' ? 'inbound' : 'outbound';
          if (_isScanning) {
            _scannerCtrl?.dispose();
            _scannerCtrl = null;
            _isScanning = false;
          }
        });
      } else {
        setState(() => _error = res['message']?.toString() ?? 'Không tìm thấy lô hàng.');
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Lỗi kết nối: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _runCheckFefo() async {
    if (_batch == null) return;
    setState(() => _loading = true);
    try {
      final res = await ApiService.checkFefo(_batch!['id'] as int);
      if (!mounted) return;
      setState(() => _fefoResult = res);
    } catch (e) {
      if (!mounted) return;
      _showSnack('Lỗi kiểm tra FEFO: $e', isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submitInbound() async {
    if (_batch == null || _selectedZoneId == null) return;
    final qty = int.tryParse(_qtyCtrl.text.trim()) ?? 0;
    if (qty <= 0) {
      _showSnack('Số lượng phải lớn hơn 0', isError: true);
      return;
    }
    setState(() => _loading = true);
    try {
      final res = await ApiService.confirmInbound(
        batchId: _batch!['id'] as int,
        zoneId: _selectedZoneId!,
        quantity: qty,
      );
      if (!mounted) return;
      if (res['success'] == true) {
        setState(() => _batch = res['batch'] as Map<String, dynamic>);
        _showSnack(res['message']?.toString() ?? 'Nhập kho thành công!');
      } else {
        _showSnack(res['message']?.toString() ?? 'Lỗi nhập kho', isError: true);
      }
    } catch (e) {
      if (!mounted) return;
      _showSnack('Lỗi kết nối: $e', isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submitOutbound() async {
    if (_batch == null) return;
    final qty = int.tryParse(_qtyCtrl.text.trim()) ?? 0;
    if (qty <= 0) {
      _showSnack('Số lượng xuất phải lớn hơn 0', isError: true);
      return;
    }
    setState(() => _loading = true);
    try {
      final res = await ApiService.confirmOutbound(
        batchId: _batch!['id'] as int,
        quantity: qty,
        reason: _outboundReason,
      );
      if (!mounted) return;
      if (res['success'] == true) {
        setState(() {
          _batch = res['batch'] as Map<String, dynamic>;
          _qtyCtrl.text = (_batch!['current_quantity'] ?? 0).toString();
        });
        _showSnack(res['message']?.toString() ?? 'Xuất kho thành công!');
      } else {
        _showSnack(res['message']?.toString() ?? 'Lỗi xuất kho', isError: true);
      }
    } catch (e) {
      if (!mounted) return;
      _showSnack('Lỗi kết nối: $e', isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _showSnack(String msg, {bool isError = false}) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(msg),
        backgroundColor: isError ? Colors.red.shade700 : const Color(0xFF198754),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Camera QR Card
          Card(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                children: [
                  if (_isScanning && _scannerCtrl != null)
                    ClipRRect(
                      borderRadius: BorderRadius.circular(12),
                      child: SizedBox(
                        height: 240,
                        child: MobileScanner(
                          controller: _scannerCtrl!,
                          onDetect: (capture) {
                            final barcodes = capture.barcodes;
                            if (barcodes.isNotEmpty) {
                              final raw = barcodes.first.rawValue;
                              if (raw != null && raw.isNotEmpty && !_loading) {
                                _manualCtrl.text = raw;
                                _lookupBatch(raw);
                              }
                            }
                          },
                        ),
                      ),
                    )
                  else
                    Container(
                      height: 120,
                      decoration: BoxDecoration(
                        color: Colors.grey.shade100,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: Colors.grey.shade300),
                      ),
                      child: const Center(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.qr_code_2, size: 48, color: Color(0xFF198754)),
                            SizedBox(height: 4),
                            Text('Bấm nút bên dưới để bật Camera quét tem QR',
                                style: TextStyle(fontSize: 12, color: Colors.black54)),
                          ],
                        ),
                      ),
                    ),
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor:
                            _isScanning ? Colors.red.shade600 : const Color(0xFF198754),
                      ),
                      onPressed: _toggleScanner,
                      icon: Icon(_isScanning ? Icons.stop : Icons.camera_alt),
                      label: Text(_isScanning ? 'Tắt Camera' : 'Bật Camera Quét QR'),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _manualCtrl,
                          decoration: const InputDecoration(
                            isDense: true,
                            hintText: 'Nhập mã lô (vd: BATCH-ENVY-001)',
                            border: OutlineInputBorder(),
                          ),
                          onSubmitted: _lookupBatch,
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _loading ? null : () => _lookupBatch(_manualCtrl.text),
                        child: const Text('Tra cứu'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),

          if (_loading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 16),
              child: Center(child: CircularProgressIndicator()),
            ),

          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Card(
                color: Colors.red.shade50,
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(_error!, style: const TextStyle(color: Colors.red)),
                ),
              ),
            ),

          if (_batch != null) ...[
            const SizedBox(height: 12),
            Card(
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Chip(
                          label: Text(_batch!['status_display'].toString(),
                              style: const TextStyle(color: Colors.white, fontSize: 12)),
                          backgroundColor: _batch!['status'] == 'in_stock'
                              ? const Color(0xFF198754)
                              : Colors.orange,
                        ),
                        Text(_batch!['batch_code'].toString(),
                            style: const TextStyle(
                                fontWeight: FontWeight.bold, color: Colors.black54)),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(_batch!['fruit_name'].toString(),
                        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                    const Divider(),
                    _infoRow('Buồng bảo quản:', _batch!['zone_name'].toString()),
                    _infoRow('Tồn kho lô:',
                        '${_batch!['current_quantity']} / ${_batch!['initial_quantity']} ${_batch!['unit']}'),
                    _infoRow('Hạn sử dụng (FEFO):', _batch!['expiry_date'].toString(),
                        valueColor: Colors.red.shade700),
                    _infoRow('Nhà cung cấp:', _batch!['supplier'].toString()),
                    const SizedBox(height: 12),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(
                            value: 'inbound',
                            icon: Icon(Icons.move_to_inbox),
                            label: Text('Nhập Kho')),
                        ButtonSegment(
                            value: 'outbound',
                            icon: Icon(Icons.outbox),
                            label: Text('Xuất FEFO')),
                      ],
                      selected: {_actionMode},
                      onSelectionChanged: (s) => setState(() => _actionMode = s.first),
                    ),
                    const SizedBox(height: 14),
                    if (_actionMode == 'inbound') ...[
                      DropdownButtonFormField<int>(
                        initialValue: _selectedZoneId,
                        decoration: const InputDecoration(
                          labelText: 'Chọn buồng bảo quản',
                          border: OutlineInputBorder(),
                          isDense: true,
                        ),
                        items: _zones
                            .map((z) => DropdownMenuItem<int>(
                                  value: z['id'] as int,
                                  child: Text(z['name'].toString()),
                                ))
                            .toList(),
                        onChanged: (v) => setState(() => _selectedZoneId = v),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _qtyCtrl,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          labelText: 'Số lượng thực nhập (${_batch!['unit']})',
                          border: const OutlineInputBorder(),
                          isDense: true,
                        ),
                      ),
                      const SizedBox(height: 12),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          style: FilledButton.styleFrom(
                              backgroundColor: const Color(0xFF198754)),
                          onPressed: _loading ? null : _submitInbound,
                          icon: const Icon(Icons.check_circle),
                          label: const Text('Xác Nhận Nhập Kho'),
                        ),
                      ),
                    ] else ...[
                      SizedBox(
                        width: double.infinity,
                        child: OutlinedButton.icon(
                          onPressed: _loading ? null : _runCheckFefo,
                          icon: const Icon(Icons.verified_outlined),
                          label: const Text('Kiểm Tra Quy Tắc FEFO'),
                        ),
                      ),
                      if (_fefoResult != null) ...[
                        const SizedBox(height: 8),
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: (_fefoResult!['is_violation'] == true)
                                ? Colors.orange.shade50
                                : Colors.green.shade50,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: (_fefoResult!['is_violation'] == true)
                                  ? Colors.orange
                                  : Colors.green,
                            ),
                          ),
                          child: Text(
                            _fefoResult!['message'].toString(),
                            style: TextStyle(
                              fontSize: 12,
                              color: (_fefoResult!['is_violation'] == true)
                                  ? Colors.orange.shade900
                                  : Colors.green.shade900,
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 10),
                      TextField(
                        controller: _qtyCtrl,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          labelText: 'Số lượng xuất (${_batch!['unit']})',
                          border: const OutlineInputBorder(),
                          isDense: true,
                        ),
                      ),
                      const SizedBox(height: 10),
                      DropdownButtonFormField<String>(
                        initialValue: _outboundReason,
                        decoration: const InputDecoration(
                          labelText: 'Lý do xuất',
                          border: OutlineInputBorder(),
                          isDense: true,
                        ),
                        items: const [
                          DropdownMenuItem(
                              value: 'Xuất bán thường', child: Text('Xuất bán thường')),
                          DropdownMenuItem(
                              value: 'Xuất hủy (Hư hỏng/Hết hạn)',
                              child: Text('Xuất hủy (Hư hỏng/Hết hạn)')),
                        ],
                        onChanged: (v) {
                          if (v != null) setState(() => _outboundReason = v);
                        },
                      ),
                      const SizedBox(height: 12),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          style: FilledButton.styleFrom(
                              backgroundColor: Colors.blue.shade700),
                          onPressed: _loading ? null : _submitOutbound,
                          icon: const Icon(Icons.outbox),
                          label: const Text('Xác Nhận Xuất Kho'),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _infoRow(String label, String value, {Color? valueColor}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(color: Colors.black54, fontSize: 13)),
          Flexible(
            child: Text(value,
                textAlign: TextAlign.end,
                style: TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                    color: valueColor ?? Colors.black87)),
          ),
        ],
      ),
    );
  }
}
