import 'package:flutter/material.dart';
import '../services/api_service.dart';
import 'login_screen.dart';
import 'qr_scan_screen.dart';
import 'batches_screen.dart';
import 'iot_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tabIndex = 0;
  String? _selectedBatchCode;

  void _openScanWithCode(String code) {
    setState(() {
      _selectedBatchCode = code;
      _tabIndex = 0;
    });
  }

  Future<void> _logout() async {
    await ApiService.logout();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(builder: (_) => const LoginScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = ApiService.currentUser ?? {};
    final fullName = user['full_name']?.toString() ?? 'Nhân viên';
    final roleDisplay = user['role_display']?.toString() ?? '';

    final pages = [
      QrScanScreen(
        initialCode: _selectedBatchCode,
        onCodeConsumed: () => _selectedBatchCode = null,
      ),
      BatchesScreen(onSelectBatch: _openScanWithCode),
      const IotScreen(),
    ];

    return Scaffold(
      appBar: AppBar(
        backgroundColor: const Color(0xFF198754),
        foregroundColor: Colors.white,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('FruitFresh Kho IoT',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            Text('$fullName ($roleDisplay)',
                style: const TextStyle(fontSize: 11, color: Colors.white70)),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Đăng xuất',
            icon: const Icon(Icons.logout),
            onPressed: _logout,
          ),
        ],
      ),
      body: pages[_tabIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.qr_code_scanner_outlined),
            selectedIcon: Icon(Icons.qr_code_scanner, color: Color(0xFF198754)),
            label: 'Quét QR FEFO',
          ),
          NavigationDestination(
            icon: Icon(Icons.inventory_2_outlined),
            selectedIcon: Icon(Icons.inventory_2, color: Color(0xFF198754)),
            label: 'Danh sách Lô',
          ),
          NavigationDestination(
            icon: Icon(Icons.thermostat_outlined),
            selectedIcon: Icon(Icons.thermostat, color: Color(0xFF198754)),
            label: 'Giám sát IoT',
          ),
        ],
      ),
    );
  }
}
