import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mindforge/core/api/api_client.dart';

/// 250 problem reports, served skip/limit like the owner route.
class _Reports implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    final q = options.queryParameters;
    final skip = int.parse('${q['skip'] ?? 0}');
    final limit = int.parse('${q['limit'] ?? 100}').clamp(1, 200);
    final rows = [
      for (var i = skip; i < 250 && i < skip + limit; i++)
        {'id': i, 'message': 'r$i'}
    ];
    return ResponseBody.fromString(jsonEncode(rows), 200, headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    });
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('the owner sees every problem report, not the newest 100', () async {
    final c = ApiClient();
    c.dio.httpClientAdapter = _Reports();
    c.setCachedTokens(token: 't', refreshToken: 'r');
    final all = await c.getOwnerFeedback();
    expect(all.length, 250);
    expect(all.map((r) => r['id']).toSet().length, 250);
  });
}
