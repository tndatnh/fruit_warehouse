import 'package:flutter/material.dart';
import 'services/api_service.dart';
import 'screens/login_screen.dart';
import 'screens/home_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await ApiService.loadSession();
  runApp(const FruitFreshMobileApp());
}

class FruitFreshMobileApp extends StatelessWidget {
  const FruitFreshMobileApp({super.key});

  @override
  Widget build(BuildContext context) {
    final isLoggedIn = ApiService.token != null;
    return MaterialApp(
      title: 'FruitFresh Kho IoT',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF198754)),
        useMaterial3: true,
      ),
      home: isLoggedIn ? const HomeScreen() : const LoginScreen(),
    );
  }
}
