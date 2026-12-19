import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:shared_preferences/shared_preferences.dart';

const String apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://10.0.2.2:5000',
);

class ApiException implements Exception {
  final String message;

  const ApiException(this.message);

  @override
  String toString() => message;
}

class RemoteBooking {
  final int id;
  final String category;
  final String serviceType;
  final String bookingDate;
  final String status;
  final String paymentStatus;
  final String labourName;

  const RemoteBooking({
    required this.id,
    required this.category,
    required this.serviceType,
    required this.bookingDate,
    required this.status,
    required this.paymentStatus,
    required this.labourName,
  });

  factory RemoteBooking.fromJson(Map<String, dynamic> json) {
    final id = json['id'];
    final parsedId = id is int ? id : int.tryParse('$id');
    if (parsedId == null) {
      throw const FormatException('Booking response has no integer id.');
    }

    return RemoteBooking(
      id: parsedId,
      category: '${json['category'] ?? ''}',
      serviceType: '${json['service_type'] ?? json['serviceType'] ?? ''}',
      bookingDate: '${json['booking_date'] ?? json['bookingDate'] ?? ''}',
      status: '${json['booking_status'] ?? json['status'] ?? 'Unknown'}',
      paymentStatus: '${json['payment_status'] ?? ''}',
      labourName: '${json['labour_name'] ?? json['name'] ?? 'Not assigned'}',
    );
  }

  RemoteBooking copyWith({String? status}) => RemoteBooking(
    id: id,
    category: category,
    serviceType: serviceType,
    bookingDate: bookingDate,
    status: status ?? this.status,
    paymentStatus: paymentStatus,
    labourName: labourName,
  );
}

class LabourMitraApi {
  static const _cookieKey = 'labourmitra_session_cookie';
  static const _authenticatedKey = 'labourmitra_session_authenticated';
  static final LabourMitraApi instance = LabourMitraApi._();

  final HttpClient _client = HttpClient()
    ..connectionTimeout = const Duration(seconds: 10);
  final Map<String, String> _cookies = {};

  LabourMitraApi._();

  Uri _uri(String path) {
    final base = Uri.parse(apiBaseUrl);
    if (!base.hasScheme || base.host.isEmpty) {
      throw const ApiException('API_BASE_URL is not a valid URL.');
    }
    return base.resolve(path);
  }

  Future<bool> hasSession() async {
    await _loadCookies();
    final preferences = await SharedPreferences.getInstance();
    return _cookies.containsKey('session') &&
        preferences.getBool(_authenticatedKey) == true;
  }

  Future<void> register({
    required String name,
    required String mobile,
    required String password,
  }) async {
    await clearSession();
    final response = await _request(
      'POST',
      '/api/register',
      jsonBody: {
        'name': name.trim(),
        'mobile': mobile.trim(),
        'password': password,
        'role': 'customer',
      },
    );
    if (response.statusCode != HttpStatus.created) {
      throw ApiException(_errorFromJson(response.body) ??
          'Registration failed (HTTP ${response.statusCode}).');
    }
  }

  Future<void> login({required String mobile, required String password}) async {
    await clearSession();
    final response = await _request(
      'POST',
      '/api/login',
      jsonBody: {'mobile': mobile.trim(), 'password': password},
    );
    if (response.statusCode != HttpStatus.ok ||
        !_cookies.containsKey('session')) {
      await clearSession();
      throw ApiException(
        _errorFromJson(response.body) ??
            'Customer sign-in failed. Check your credentials and try again.',
      );
    }
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_authenticatedKey, true);
  }

  Future<void> logout() async {
    await clearSession();
  }

  Future<int> createBooking({
    required String category,
    required String serviceType,
    required String bookingDate,
    String? area,
    String bookingType = 'full_day',
    int? selectedHours,
  }) async {
    final response = await _request(
      'POST',
      '/api/bookings',
      jsonBody: {
        'category': category,
        'service_type': serviceType,
        'booking_date': bookingDate,
        'area': area,
        'booking_type': bookingType,
        'selected_hours': selectedHours,
      },
    );
    if (response.statusCode != HttpStatus.created) {
      throw ApiException(_errorFromJson(response.body) ??
          'Could not create booking (HTTP ${response.statusCode}).');
    }
    try {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final id = data['id'];
      final parsedId = id is int ? id : int.tryParse('$id');
      if (parsedId == null) {
        throw const FormatException('Booking response has no integer id.');
      }
      return parsedId;
    } on FormatException catch (error) {
      throw ApiException('Invalid booking response: ${error.message}');
    } on TypeError {
      throw const ApiException('Invalid booking response from the backend.');
    }
  }

  Future<List<RemoteBooking>> fetchCustomerBookings() async {
    final response = await _request('GET', '/api/customer/bookings');
    if (response.statusCode == HttpStatus.unauthorized ||
        (response.statusCode >= 300 &&
            response.statusCode < 400 &&
            (response.headers.value(HttpHeaders.locationHeader) ?? '').contains(
              '/login',
            ))) {
      await clearSession();
      throw const ApiException('Your session expired. Please sign in again.');
    }
    if (response.statusCode == HttpStatus.notFound) {
      throw const ApiException(
        'The backend has no JSON bookings endpoint yet '
        '(expected GET /api/customer/bookings).',
      );
    }
    if (response.statusCode != HttpStatus.ok) {
      throw ApiException(
        'Could not load bookings (HTTP ${response.statusCode}).',
      );
    }

    try {
      final decoded = jsonDecode(response.body);
      final records = decoded is List
          ? decoded
          : (decoded as Map<String, dynamic>)['bookings'] as List<dynamic>;
      return records
          .map(
            (record) => RemoteBooking.fromJson(record as Map<String, dynamic>),
          )
          .toList();
    } on FormatException catch (error) {
      throw ApiException('Invalid bookings response: ${error.message}');
    } on TypeError {
      throw const ApiException(
        'The bookings endpoint must return a JSON array of booking records.',
      );
    }
  }

  Future<String> fetchBookingStatus(int bookingId) async {
    final response = await _request('GET', '/api/matching/$bookingId');
    if (response.statusCode == HttpStatus.unauthorized) {
      await clearSession();
      throw const ApiException('Your session expired. Please sign in again.');
    }
    if (response.statusCode != HttpStatus.ok) {
      throw ApiException(
        'Could not refresh booking #$bookingId (HTTP ${response.statusCode}).',
      );
    }
    try {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final status = data['status'];
      if (status is! String || status.isEmpty) {
        throw const FormatException('Response does not contain a status.');
      }
      return status;
    } on FormatException catch (error) {
      throw ApiException('Invalid status response: ${error.message}');
    } on TypeError {
      throw const ApiException('Invalid status response from the backend.');
    }
  }

  Future<void> clearSession() async {
    _cookies.clear();
    final preferences = await SharedPreferences.getInstance();
    await preferences.remove(_cookieKey);
    await preferences.remove(_authenticatedKey);
  }

  Future<_ApiResponse> _request(
    String method,
    String path, {
    Map<String, String>? form,
    Map<String, dynamic>? jsonBody,
    Map<String, String> headers = const {},
  }) async {
    try {
      await _loadCookies();
      final request = await _client.openUrl(method, _uri(path));
      request.followRedirects = false;
      request.headers.set(
        HttpHeaders.acceptHeader,
        'application/json, text/html',
      );
      if (_cookies.isNotEmpty) {
        request.headers.set(
          HttpHeaders.cookieHeader,
          _cookies.entries
              .map((cookie) => '${cookie.key}=${cookie.value}')
              .join('; '),
        );
      }
      headers.forEach((name, value) => request.headers.set(name, value));
      if (form != null) {
        request.headers.set(
          HttpHeaders.contentTypeHeader,
          'application/x-www-form-urlencoded',
        );
        request.write(Uri(queryParameters: form).query);
      } else if (jsonBody != null) {
        request.headers.set(
          HttpHeaders.contentTypeHeader,
          'application/json',
        );
        request.write(jsonEncode(jsonBody));
      }

      final response = await request.close().timeout(
        const Duration(seconds: 15),
      );
      await _updateCookies(response.cookies);
      final body = await utf8.decoder
          .bind(response)
          .join()
          .timeout(const Duration(seconds: 15));
      return _ApiResponse(response.statusCode, response.headers, body);
    } on ApiException {
      rethrow;
    } on SocketException {
      throw const ApiException(
        'Cannot reach the LabourMitra backend. Check that it is running and '
        'API_BASE_URL points to this device’s reachable address.',
      );
    } on TimeoutException {
      throw const ApiException('The backend request timed out.');
    } on HttpException {
      throw const ApiException('The backend connection was interrupted.');
    } on HandshakeException {
      throw const ApiException(
        'Could not establish a secure backend connection.',
      );
    }
  }

  Future<void> _loadCookies() async {
    if (_cookies.isNotEmpty) return;
    final preferences = await SharedPreferences.getInstance();
    final saved = preferences.getString(_cookieKey);
    if (saved == null || saved.isEmpty) return;
    for (final item in saved.split(';')) {
      final separator = item.indexOf('=');
      if (separator > 0) {
        _cookies[item.substring(0, separator).trim()] = item
            .substring(separator + 1)
            .trim();
      }
    }
  }

  Future<void> _updateCookies(List<Cookie> cookies) async {
    for (final cookie in cookies) {
      if (cookie.value.isEmpty || cookie.maxAge == 0) {
        _cookies.remove(cookie.name);
      } else {
        _cookies[cookie.name] = cookie.value;
      }
    }
    final preferences = await SharedPreferences.getInstance();
    if (_cookies.isEmpty) {
      await preferences.remove(_cookieKey);
    } else {
      await preferences.setString(
        _cookieKey,
        _cookies.entries
            .map((cookie) => '${cookie.key}=${cookie.value}')
            .join('; '),
      );
    }
  }

  String? _errorFromJson(String body) {
    try {
      final data = jsonDecode(body);
      if (data is Map<String, dynamic> && data['error'] is String) {
        return data['error'] as String;
      }
    } on FormatException {
      return null;
    }
    return null;
  }

}

class _ApiResponse {
  final int statusCode;
  final HttpHeaders headers;
  final String body;

  const _ApiResponse(this.statusCode, this.headers, this.body);
}
