import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mindforge/core/api/api_client.dart';

/// Fails the first request with [error], then answers 200.
/// A failure after the request was "processed" stands in for a reply lost
/// on the way back: the server already applied the write.
class _FlakyAdapter implements HttpClientAdapter {
  _FlakyAdapter(this.error);
  final DioException Function(RequestOptions) error;
  int failures = 1;
  int calls = 0;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    calls++;
    if (failures > 0) {
      failures--;
      throw error(options);
    }
    return ResponseBody.fromString(jsonEncode({'ok': true}), 200, headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    });
  }

  @override
  void close({bool force = false}) {}
}

DioException _lostReply(RequestOptions o) => DioException(
      requestOptions: o,
      type: DioExceptionType.unknown,
      error: const SocketException('Connection reset by peer'),
    );

DioException _refused(RequestOptions o) => DioException.connectionError(
      requestOptions: o,
      reason: 'Connection refused',
      error: const SocketException('Connection refused'),
    );

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  ApiClient clientWith(_FlakyAdapter adapter) {
    final c = ApiClient();
    c.dio.httpClientAdapter = adapter;
    c.setCachedTokens(token: 't', refreshToken: 'r');
    return c;
  }

  test('a POST whose reply was lost is not sent again', () async {
    final adapter = _FlakyAdapter(_lostReply);
    final c = clientWith(adapter);
    await expectLater(
      c.dio.post('/teacher/tests/generate', data: {'n': 1}),
      throwsA(isA<DioException>()),
    );
    expect(adapter.calls, 1);
  });

  test('a DELETE whose reply was lost is not sent again', () async {
    final adapter = _FlakyAdapter(_lostReply);
    final c = clientWith(adapter);
    await expectLater(
      c.dio.delete('/teacher/tests/5'),
      throwsA(isA<DioException>()),
    );
    expect(adapter.calls, 1);
  });

  test('a GET is still retried after a dropped connection', () async {
    final adapter = _FlakyAdapter(_lostReply);
    final c = clientWith(adapter);
    final res = await c.dio.get('/student/profile');
    expect(res.statusCode, 200);
    expect(adapter.calls, 2);
  });

  test('a POST that never connected is retried', () async {
    final adapter = _FlakyAdapter(_refused);
    final c = clientWith(adapter);
    final res = await c.dio.post('/auth/login', data: {'u': 'x'});
    expect(res.statusCode, 200);
    expect(adapter.calls, 2);
  });

  test('a POST with an idempotency key is retried', () async {
    final adapter = _FlakyAdapter(_lostReply);
    final c = clientWith(adapter);
    final res = await c.dio.post('/admin/fees/payments',
        data: {'a': 1},
        options: Options(headers: {'X-Idempotency-Key': 'k1'}));
    expect(res.statusCode, 200);
    expect(adapter.calls, 2);
  });

  test('timeouts and HTTP errors are never retried', () {
    final o = RequestOptions(path: '/x', method: 'GET');
    expect(
        shouldRetryRequest(DioException(
            requestOptions: o, type: DioExceptionType.receiveTimeout)),
        isFalse);
    expect(
        shouldRetryRequest(DioException(
            requestOptions: o,
            type: DioExceptionType.badResponse,
            response: Response(requestOptions: o, statusCode: 500))),
        isFalse);
  });
}
