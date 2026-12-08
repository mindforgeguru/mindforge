import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';

/// A school with 110 online quizzes (newest) and 1 older offline paper.
/// Like the real route, it refuses a limit over 100 and filters test_type.
class _TestsServer implements HttpClientAdapter {
  final limits = <int>[];

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    final q = options.queryParameters;
    final limit = int.parse('${q['limit'] ?? 20}');
    final skip = int.parse('${q['skip'] ?? 0}');
    limits.add(limit);
    if (limit > 100) {
      return ResponseBody.fromString('{"detail":"limit"}', 422, headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      });
    }
    final all = [
      for (var i = 0; i < 110; i++) _test(i, 'online'),
      _test(999, 'offline'),
    ].where((t) => q['test_type'] == null || t['test_type'] == q['test_type'])
        .toList();
    final page = all.skip(skip).take(limit).toList();
    return ResponseBody.fromString(jsonEncode(page), 200, headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    });
  }

  Map<String, dynamic> _test(int id, String type) => {
        'id': id, 'title': 'T$id', 'teacher_id': 1, 'grade': 8,
        'subject': 'Physics', 'test_type': type, 'questions': [],
        'total_marks': 5, 'is_published': true,
        'created_at': '2026-11-01T00:00:00Z',
      };

  @override
  void close({bool force = false}) {}
}

(ProviderContainer, _TestsServer) _setup() {
  final server = _TestsServer();
  final client = ApiClient();
  client.dio.httpClientAdapter = server;
  client.setCachedTokens(token: 't', refreshToken: 'r');
  return (
    ProviderContainer(overrides: [apiClientProvider.overrideWithValue(client)]),
    server
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('Load more past 100 tests pages instead of asking for 120', () async {
    final (c, server) = _setup();
    final tests = await c.read(teacherTestsProvider((null, 120)).future);
    expect(tests.length, 111);
    expect(server.limits.every((l) => l <= 100), isTrue);
  });

  test('the first page still asks for just 20', () async {
    final (c, server) = _setup();
    expect((await c.read(teacherTestsProvider((null, 20)).future)).length, 20);
    expect(server.limits, [20]);
  });

  test('marks entry lists an offline paper older than 100 quizzes', () async {
    final (c, _) = _setup();
    final tests = await c.read(teacherOfflineTestsProvider(8).future);
    expect(tests.map((t) => t.id), [999]);
  });

  test('fetchAllPages stops at maxRows', () async {
    final sizes = <int>[];
    final all = await fetchAllPages((s, l) async {
      sizes.add(l);
      return List.filled(l, 0);
    }, pageSize: 100, maxRows: 250);
    expect(all.length, 250);
    expect(sizes, [100, 100, 50]);
  });
}
