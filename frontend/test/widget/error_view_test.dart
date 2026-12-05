import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/error_view.dart';

DioException _bad(int status, Object? data) {
  final req = RequestOptions(path: '/x');
  return DioException(
    requestOptions: req,
    type: DioExceptionType.badResponse,
    response: Response(requestOptions: req, statusCode: status, data: data),
  );
}

Future<String> _shown(WidgetTester t, Object error) async {
  await t.pumpWidget(MaterialApp(home: Scaffold(body: ErrorView(error: error, onRetry: () {}))));
  return (t.widget<Text>(find.byType(Text).first)).data!;
}

void main() {
  testWidgets("a refusal shows the server's reason", (t) async {
    expect(await _shown(t, _bad(403, {'detail': "This school's access has been suspended."})),
        "This school's access has been suspended.");
    expect(await _shown(t, _bad(404, {'detail': 'Test not found.'})), 'Test not found.');
  });
  testWidgets('outages keep the friendly text', (t) async {
    expect(await _shown(t, _bad(500, 'boom')), startsWith('Server error'));
    expect(await _shown(t, _bad(401, {'detail': 'x'})), startsWith('Session expired'));
    final offline = DioException(requestOptions: RequestOptions(path: '/x'), type: DioExceptionType.connectionError);
    expect(await _shown(t, offline), startsWith("Can't reach MindForge"));
  });
}
