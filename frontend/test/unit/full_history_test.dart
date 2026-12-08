import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/features/parent/providers/parent_provider.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';

/// A server holding [attendance] attendance rows and [grades] grade rows,
/// answering skip/limit like the real routes (capped at 200 a page).
class _PagedServer implements HttpClientAdapter {
  _PagedServer({this.attendance = 0, this.grades = 0});
  final int attendance;
  final int grades;
  int requests = 0;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests++;
    final q = options.queryParameters;
    final skip = int.parse('${q['skip'] ?? 0}');
    final limit = int.parse('${q['limit'] ?? 50}').clamp(1, 200);
    final isGrades = options.path.endsWith('/grades');
    final total = isGrades ? grades : attendance;
    final rows = [
      for (var i = skip; i < total && i < skip + limit; i++)
        isGrades
            ? {
                'id': i, 'student_id': 1, 'subject': 'Physics',
                'chapter': 'c$i', 'marks_obtained': 10, 'max_marks': 20,
                'percentage': 50, 'grade_type': 'offline',
                'created_at': '2026-11-01T00:00:00Z',
              }
            : {
                'id': i, 'student_id': 1, 'grade': 8, 'period': i % 8 + 1,
                'date': '2026-10-01', 'status': 'present',
                'created_at': '2026-10-01T00:00:00Z',
              },
    ];
    return ResponseBody.fromString(jsonEncode(rows), 200, headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    });
  }

  @override
  void close({bool force = false}) {}
}

ProviderContainer _container(_PagedServer server) {
  final client = ApiClient();
  client.dio.httpClientAdapter = server;
  client.setCachedTokens(token: 't', refreshToken: 'r');
  return ProviderContainer(
      overrides: [apiClientProvider.overrideWithValue(client)]);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('fetchAllPages stops at the first short page', () async {
    final skips = <int>[];
    final all = await fetchAllPages((skip, limit) async {
      skips.add(skip);
      return List.filled(skip < 400 ? limit : 7, 0);
    });
    expect(all.length, 407);
    expect(skips, [0, 200, 400]);
  });

  test('fetchAllPages gives up after maxPages', () async {
    var calls = 0;
    await fetchAllPages((s, l) async {
      calls++;
      return List.filled(l, 0);
    }, maxPages: 3);
    expect(calls, 3);
  });

  // Attendance is one row per period: 450 is about two months of school.
  // The screens asked for 200, so earlier months looked empty.
  test('student attendance loads every period, not the newest 200', () async {
    final c = _container(_PagedServer(attendance: 450));
    expect((await c.read(studentAttendanceProvider.future)).length, 450);
  });

  test('parent attendance loads every period', () async {
    final c = _container(_PagedServer(attendance: 450));
    expect((await c.read(parentChildAttendanceProvider.future)).length, 450);
  });

  // Analysis averages these; it saw only the newest 50 per subject.
  test('student and parent grades load every test', () async {
    final s = _container(_PagedServer(grades: 120));
    expect(
        (await s.read(studentOfflineGradesProvider('Physics').future)).length,
        120);
    expect(
        (await s.read(studentOnlineGradesProvider('Physics').future)).length,
        120);
    final p = _container(_PagedServer(grades: 120));
    expect(
        (await p.read(parentChildOfflineGradesProvider('Physics').future))
            .length,
        120);
  });
}
