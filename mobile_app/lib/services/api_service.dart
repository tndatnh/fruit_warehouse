import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiService {
  static const String _keyBaseUrl = 'fruitfresh_base_url';
  static const String _keyToken = 'fruitfresh_token';
  static const String _keyUser = 'fruitfresh_user';

  static String baseUrl = 'https://tiendat-fruit-iot.loca.lt';
  static String? token;
  static Map<String, dynamic>? currentUser;

  static Future<void> loadSession() async {
    final prefs = await SharedPreferences.getInstance();
    baseUrl = prefs.getString(_keyBaseUrl) ?? 'https://tiendat-fruit-iot.loca.lt';
    token = prefs.getString(_keyToken);
    final userStr = prefs.getString(_keyUser);
    if (userStr != null) {
      currentUser = jsonDecode(userStr) as Map<String, dynamic>;
    }
  }

  static Future<void> saveBaseUrl(String url) async {
    final cleaned = url.trim().replaceAll(RegExp(r'/+$'), '');
    baseUrl = cleaned;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyBaseUrl, cleaned);
  }

  static Future<void> logout() async {
    token = null;
    currentUser = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_keyToken);
    await prefs.remove(_keyUser);
  }

  static Map<String, String> _headers({bool withAuth = true}) {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'bypass-tunnel-reminder': 'true',
    };
    if (withAuth && token != null) {
      headers['Authorization'] = 'Bearer $token';
    }
    return headers;
  }

  static Future<Map<String, dynamic>> login(
      String url, String username, String password) async {
    await saveBaseUrl(url);
    final uri = Uri.parse('$baseUrl/api/mobile/login/');
    final res = await http
        .post(
          uri,
          headers: _headers(withAuth: false),
          body: jsonEncode({'username': username, 'password': password}),
        )
        .timeout(const Duration(seconds: 15));

    final data = jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
    if (res.statusCode == 200 && data['success'] == true) {
      token = data['token'] as String;
      currentUser = data['user'] as Map<String, dynamic>;
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_keyToken, token!);
      await prefs.setString(_keyUser, jsonEncode(currentUser));
    }
    return data;
  }

  static Future<Map<String, dynamic>> getBatches({String status = ''}) async {
    final query = status.isNotEmpty ? '?status=$status' : '';
    final res = await http
        .get(Uri.parse('$baseUrl/api/mobile/batches/$query'), headers: _headers())
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  static Future<Map<String, dynamic>> getBatchInfo(String code) async {
    final encoded = Uri.encodeQueryComponent(code.trim());
    final res = await http
        .get(Uri.parse('$baseUrl/api/mobile/batch-info/?code=$encoded'),
            headers: _headers())
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  static Future<Map<String, dynamic>> checkFefo(int batchId) async {
    final res = await http
        .get(Uri.parse('$baseUrl/api/mobile/check-fefo/?batch_id=$batchId'),
            headers: _headers())
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  static Future<Map<String, dynamic>> confirmInbound({
    required int batchId,
    required int zoneId,
    required int quantity,
  }) async {
    final res = await http
        .post(
          Uri.parse('$baseUrl/api/mobile/confirm-inbound/'),
          headers: _headers(),
          body: jsonEncode({
            'batch_id': batchId,
            'zone_id': zoneId,
            'quantity': quantity,
          }),
        )
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  static Future<Map<String, dynamic>> confirmOutbound({
    required int batchId,
    required int quantity,
    required String reason,
  }) async {
    final res = await http
        .post(
          Uri.parse('$baseUrl/api/mobile/confirm-outbound/'),
          headers: _headers(),
          body: jsonEncode({
            'batch_id': batchId,
            'quantity': quantity,
            'reason': reason,
          }),
        )
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  static Future<Map<String, dynamic>> getIotStatus() async {
    final res = await http
        .get(Uri.parse('$baseUrl/api/mobile/iot-status/'), headers: _headers())
        .timeout(const Duration(seconds: 15));
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }
}
